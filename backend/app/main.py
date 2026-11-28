"""HTTP API (Starlette, the ASGI toolkit FastAPI is built on).

Run locally:  uvicorn app.main:app --reload   (from the backend/ folder)
"""

from __future__ import annotations

import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Callable

from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .ai import AIError
from .analysis import Analyzer, NotFood
from .config import BACKEND_DIR, Settings, settings as default_settings
from .db import Database
from .images import InvalidImage
from .journal import InvalidMeal, Journal, NotFound
from .limits import QuotaExceeded, RateLimiter, UsageLimiter
from .schemas import VISITOR_ID, GoalsIn, MealIn, valid_day
from .usda import UsdaClient, UsdaError

log = logging.getLogger("food_journal")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

FRONTEND_DIST = BACKEND_DIR.parent / "frontend" / "dist"


class BadRequest(Exception):
    pass


def error(message: str, status: int, **extra: Any) -> JSONResponse:
    return JSONResponse({"error": message, **extra}, status_code=status)


def client_ip(request: Request) -> str:
    """Best-effort client address behind the hosting proxy.

    The left-most X-Forwarded-For entry can be written by the client, so the
    right-most one (added by the closest trusted proxy) is used instead.
    """
    cloudflare = request.headers.get("cf-connecting-ip")
    if cloudflare:
        return cloudflare.strip()
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def visitor_id(request: Request) -> str:
    value = request.headers.get("x-visitor-id") or request.query_params.get("visitor") or ""
    if not VISITOR_ID.match(value):
        raise BadRequest("Identifiant de visiteur manquant ou invalide.")
    return value.lower()


def day_param(request: Request) -> str:
    try:
        return valid_day(request.query_params.get("date", ""))
    except ValueError as exc:
        raise BadRequest("Paramètre date invalide (format AAAA-MM-JJ).") from exc


async def json_body(request: Request) -> Any:
    try:
        return await request.json()
    except ValueError as exc:
        raise BadRequest("Corps de requête JSON invalide.") from exc


async def read_limited(request: Request, max_bytes: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes:
        raise InvalidImage(f"Image trop volumineuse (maximum {max_bytes // 1_000_000} Mo).")
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > max_bytes:
            raise InvalidImage(f"Image trop volumineuse (maximum {max_bytes // 1_000_000} Mo).")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise InvalidImage("Aucune image reçue.")
    return data


def validation_message(exc: ValidationError) -> str:
    first = exc.errors()[0] if exc.errors() else {}
    location = ".".join(str(part) for part in first.get("loc", ()))
    return f"Donnée invalide ({location}) : {first.get('msg', 'valeur incorrecte')}."


def create_app(settings: Settings | None = None) -> Starlette:
    settings = settings or default_settings
    db = Database(settings)
    usda = UsdaClient(settings, db)
    journal = Journal(db, usda)
    limiter = UsageLimiter(settings, db)
    analyzer = Analyzer(settings, usda, journal, limiter)
    rate_limiter = RateLimiter(settings.requests_per_minute_per_ip)
    state = {"schema_ready": False}

    def ensure_schema() -> None:
        if not state["schema_ready"]:
            db.init_schema()
            state["schema_ready"] = True

    async def call(fn: Callable[..., Any], *args: Any) -> Any:
        """Run blocking work (database, HTTP calls) outside the event loop."""
        await run_in_threadpool(ensure_schema)
        return await run_in_threadpool(fn, *args)

    def is_demo(request: Request) -> bool:
        code = request.headers.get("x-demo-code", "")
        return bool(settings.demo_access_code) and code == settings.demo_access_code

    # -- endpoints ----------------------------------------------------------
    async def health(request: Request) -> Response:
        try:
            await call(db.ping)
            database = "ok"
        except Exception:  # noqa: BLE001 - reported, not raised
            log.exception("Database health check failed")
            database = "error"
        return JSONResponse(
            {
                "status": "ok" if database == "ok" else "degraded",
                "database": database,
                "database_engine": "postgresql" if db.postgres else "sqlite",
                "ai_provider": settings.ai_provider,
                "ai_configured": settings.ai_configured and settings.ai_enabled,
                "usda_key": "demo" if settings.usda_api_key == "DEMO_KEY" else "configured",
                "limits": {
                    "per_visitor_per_day": settings.analysis_limit_per_visitor,
                    "per_ip_per_day": settings.analysis_limit_per_ip,
                    "server_per_day": settings.analysis_limit_global,
                },
            }
        )

    async def usage(request: Request) -> Response:
        vid = visitor_id(request)
        remaining = await call(limiter.remaining_for_visitor, vid)
        return JSONResponse(
            {
                "remaining_analyses": None if is_demo(request) else remaining,
                "limit_per_day": settings.analysis_limit_per_visitor,
                "demo": is_demo(request),
            }
        )

    async def analyze(request: Request) -> Response:
        vid = visitor_id(request)
        data = await read_limited(request, settings.max_upload_mb * 1_000_000)
        result = await call(analyzer.analyze, data, vid, client_ip(request), is_demo(request))
        return JSONResponse(result)

    async def food_search(request: Request) -> Response:
        query = (request.query_params.get("q") or "").strip()
        if len(query) < 2:
            raise BadRequest("Entrez au moins 2 caractères.")
        foods = await call(usda.search, query[:100], 10)
        return JSONResponse({"foods": [food.to_dict() for food in foods]})

    async def summary(request: Request) -> Response:
        return JSONResponse(await call(journal.summary, visitor_id(request), day_param(request)))

    async def history(request: Request) -> Response:
        raw_days = request.query_params.get("days", "7")
        days = int(raw_days) if raw_days.isdigit() else 0
        if not 1 <= days <= 31:
            raise BadRequest("Paramètre days invalide (1 à 31).")
        return JSONResponse(await call(journal.history, visitor_id(request), day_param(request), days))

    async def meals(request: Request) -> Response:
        vid = visitor_id(request)
        if request.method == "POST":
            meal = MealIn.model_validate(await json_body(request))
            return JSONResponse(await call(journal.create_meal, vid, meal), status_code=201)
        return JSONResponse({"meals": await call(journal.list_meals, vid, day_param(request))})

    async def meal_detail(request: Request) -> Response:
        vid = visitor_id(request)
        meal_id = request.path_params["meal_id"]
        if request.method == "PUT":
            meal = MealIn.model_validate(await json_body(request))
            return JSONResponse(await call(journal.update_meal, vid, meal_id, meal))
        if request.method == "DELETE":
            await call(journal.delete_meal, vid, meal_id)
            return Response(status_code=204)
        return JSONResponse(await call(journal.get_meal, vid, meal_id))

    async def image(request: Request) -> Response:
        jpeg = await call(journal.get_image, visitor_id(request), request.path_params["image_id"])
        return Response(jpeg, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})

    async def goals(request: Request) -> Response:
        vid = visitor_id(request)
        if request.method == "PUT":
            new_goals = GoalsIn.model_validate(await json_body(request))
            return JSONResponse(await call(journal.set_goals, vid, new_goals))
        return JSONResponse(await call(journal.get_goals, vid))

    routes: list[Any] = [
        Route("/api/health", health),
        Route("/api/usage", usage),
        Route("/api/analyze", analyze, methods=["POST"]),
        Route("/api/foods/search", food_search),
        Route("/api/summary", summary),
        Route("/api/history", history),
        Route("/api/meals", meals, methods=["GET", "POST"]),
        Route("/api/meals/{meal_id:str}", meal_detail, methods=["GET", "PUT", "DELETE"]),
        Route("/api/images/{image_id:str}", image),
        Route("/api/goals", goals, methods=["GET", "PUT"]),
    ]
    if FRONTEND_DIST.is_dir():
        # Optional: serve the built frontend from the same server (local demo).
        routes.append(Mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend"))

    # -- errors -----------------------------------------------------------
    async def handle(request: Request, exc: Exception) -> Response:
        mapping: dict[type, int] = {
            BadRequest: 400,
            InvalidImage: 400,
            NotFound: 404,
            InvalidMeal: 422,
            NotFood: 422,
            QuotaExceeded: 429,
            UsdaError: 502,
        }
        if isinstance(exc, AIError):
            return error(str(exc), exc.status)
        if isinstance(exc, QuotaExceeded):
            # "scope" tells the app whether the visitor's own daily quota is used up.
            return error(str(exc), 429, scope=exc.scope.split(":")[0])
        if isinstance(exc, ValidationError):
            return error(validation_message(exc), 422)
        for kind, status in mapping.items():
            if isinstance(exc, kind):
                return error(str(exc), status)
        log.exception("Unexpected error on %s %s", request.method, request.url.path, exc_info=exc)
        return error("Erreur interne du serveur. Réessayez.", 500)

    handled = [BadRequest, InvalidImage, NotFound, InvalidMeal, NotFood, QuotaExceeded,
               UsdaError, AIError, ValidationError, Exception]

    # -- middleware ---------------------------------------------------------
    class GuardMiddleware:
        """Per-IP rate limit, and JSON 500 errors that keep the CORS headers.

        It runs inside the CORS middleware, so even an unexpected error reaches
        the browser as a readable message instead of a "network error".
        """

        def __init__(self, app: Any) -> None:
            self.app = app

        async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
            if scope["type"] != "http":
                await self.app(scope, receive, send)
                return
            if scope["path"].startswith("/api/") and scope["method"] != "OPTIONS":
                if not rate_limiter.allow(client_ip(Request(scope))):
                    await error("Trop de requêtes. Patientez une minute.", 429)(scope, receive, send)
                    return
            started = False

            async def tracking_send(message: dict) -> None:
                nonlocal started
                if message["type"] == "http.response.start":
                    started = True
                await send(message)

            try:
                await self.app(scope, receive, tracking_send)
            except Exception:  # noqa: BLE001 - logged, then answered as JSON
                log.exception("Unexpected error on %s %s", scope.get("method"), scope.get("path"))
                if started:
                    raise
                await error("Erreur interne du serveur. Réessayez.", 500)(scope, receive, send)

    origin_regex = settings.allowed_origin_regex or None
    if origin_regex:
        re.compile(origin_regex)  # fail fast on a bad pattern

    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        if settings.usda_api_key == "DEMO_KEY":
            log.warning("USDA_API_KEY is DEMO_KEY (about 30 searches per hour): set a free personal key.")
        if not settings.ai_configured:
            log.warning("No API key configured for AI provider %r: analysis is disabled.", settings.ai_provider)
        try:
            await run_in_threadpool(ensure_schema)
            log.info("Database ready (%s)", "postgresql" if db.postgres else "sqlite")
        except Exception:  # noqa: BLE001 - retried on the next request
            log.exception("Database not ready at startup; will retry on first request")
        yield

    return Starlette(
        routes=routes,
        middleware=[
            Middleware(
                CORSMiddleware,
                allow_origins=settings.allowed_origins,
                allow_origin_regex=origin_regex,
                allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
                allow_headers=["Content-Type", "X-Visitor-Id", "X-Demo-Code"],
                max_age=3600,
            ),
            Middleware(GuardMiddleware),
        ],
        exception_handlers={kind: handle for kind in handled},
        lifespan=lifespan,
    )


app = create_app()
