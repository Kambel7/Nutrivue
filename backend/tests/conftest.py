"""Shared test fixtures.

External services (vision model, USDA) are replaced by a small local HTTP
server returning responses in the documented formats. This mock lives only
in the tests: the application itself always calls the real services.
"""

from __future__ import annotations

import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from PIL import Image
from starlette.testclient import TestClient

from app.config import Settings
from app.main import create_app

VISITOR = "0f8fad5b-d9cb-469f-a165-70867728950e"
OTHER_VISITOR = "7c9e6679-7425-40de-944b-e07fc1f90ae7"


def nutrient(nid: int, number: str, name: str, unit: str, value: float) -> dict:
    return {"nutrientId": nid, "nutrientNumber": number, "nutrientName": name, "unitName": unit, "value": value}


def usda_food(fdc_id: int, description: str, data_type: str, kcal: float, protein: float, carbs: float, fat: float) -> dict:
    return {
        "fdcId": fdc_id,
        "description": description,
        "dataType": data_type,
        "foodNutrients": [
            nutrient(1003, "203", "Protein", "G", protein),
            nutrient(1004, "204", "Total lipid (fat)", "G", fat),
            nutrient(1005, "205", "Carbohydrate, by difference", "G", carbs),
            nutrient(1062, "268", "Energy", "KJ", round(kcal * 4.184, 1)),
            nutrient(1008, "208", "Energy", "KCAL", kcal),
        ],
    }


# Search results keyed by query keyword (test data in the USDA response format).
USDA_DB = {
    "rice": [
        usda_food(1001, "Rice, white, long-grain, regular, raw, unenriched", "SR Legacy", 365, 7.1, 80.0, 0.7),
        usda_food(1002, "Rice, white, long-grain, regular, cooked, unenriched", "SR Legacy", 130, 2.7, 28.2, 0.3),
    ],
    "chicken": [
        usda_food(2001, "Chicken, broilers or fryers, breast, meat only, cooked, roasted", "SR Legacy", 165, 31.0, 0.0, 3.6),
    ],
    "broccoli": [
        usda_food(3001, "Broccoli, raw", "SR Legacy", 34, 2.8, 6.6, 0.4),
        usda_food(3002, "Broccoli, cooked, boiled, drained, without salt", "SR Legacy", 35, 2.4, 7.2, 0.4),
    ],
}


class MockUpstream:
    def __init__(self) -> None:
        self.ai_answer: dict | str = {
            "is_food": True,
            "dish_name": "Poulet, riz et brocoli",
            "ingredients": [
                {"name": "Riz blanc", "usda_query": "rice white cooked", "grams": 150, "confidence": "high"},
                {"name": "Poulet", "usda_query": "chicken breast roasted", "grams": 120, "confidence": "high"},
                {"name": "Brocoli", "usda_query": "broccoli boiled", "grams": 80, "confidence": "medium"},
                {"name": "Sauce mystère", "usda_query": "zzzunknown sauce", "grams": 20, "confidence": "low"},
            ],
        }
        self.ai_status: dict[str, int] = {}  # model -> forced HTTP status
        self.usda_status = 200
        self.ai_calls: list[str] = []
        self.usda_calls: list[str] = []
        upstream = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:  # keep test output quiet
                pass

            def _send(self, status: int, payload: object) -> None:
                body = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:  # noqa: N802 - http.server naming
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length)
                if self.path.startswith("/usda/"):
                    self._usda(json.loads(raw or b"{}").get("query", ""))
                    return
                model = self.path.split("/models/")[-1].split(":")[0]
                upstream.ai_calls.append(model)
                status = upstream.ai_status.get(model, 200)
                if status != 200:
                    self._send(status, {"error": {"code": status, "message": "mock error"}})
                    return
                text = upstream.ai_answer if isinstance(upstream.ai_answer, str) else json.dumps(upstream.ai_answer)
                self._send(200, {"candidates": [{"content": {"parts": [{"text": text}]}}]})

            def _usda(self, query: str) -> None:
                upstream.usda_calls.append(query)
                if upstream.usda_status != 200:
                    self._send(upstream.usda_status, {"error": "mock"})
                    return
                foods = [f for key, values in USDA_DB.items() if key in query for f in values]
                self._send(200, {"totalHits": len(foods), "foods": foods})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()


@pytest.fixture
def upstream():
    mock = MockUpstream()
    yield mock
    mock.close()


@pytest.fixture
def settings(tmp_path, upstream) -> Settings:
    s = Settings()
    s.database_url = ""
    s.sqlite_path = str(tmp_path / "test.db")
    s.ai_provider = "gemini"
    s.gemini_api_key = "test-key"
    s.gemini_models = ["model-a", "model-b"]
    s.gemini_base_url = upstream.url + "/gemini"
    s.usda_base_url = upstream.url + "/usda"
    s.usda_api_key = "test"
    s.analysis_limit_per_visitor = 3
    s.analysis_limit_per_ip = 10
    s.analysis_limit_global = 50
    s.demo_access_code = "demo-123"
    s.requests_per_minute_per_ip = 1000
    s.ai_timeout_seconds = 5
    s.usda_timeout_seconds = 5
    return s


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def meal_photo() -> bytes:
    image = Image.new("RGB", (640, 480), (230, 220, 200))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def headers(visitor: str = VISITOR, **extra: str) -> dict[str, str]:
    return {"X-Visitor-Id": visitor, "Content-Type": "image/jpeg", **extra}
