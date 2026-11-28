"""Food recognition with an existing multimodal vision model.

The model only does two things: name the visible ingredients and estimate
their weight in grams. Nutritional values never come from the model: they
are calculated from USDA FoodData Central (see analysis.py).

Supported providers: Google Gemini (default), OpenAI, Anthropic.
"""

from __future__ import annotations

import base64
import json
import re
from typing import Any, Literal

import requests
from pydantic import BaseModel, Field, ValidationError, field_validator

from .config import Settings

PROMPT = """You are a nutrition assistant. Analyze the attached photo of a meal.

Rules:
- List every VISIBLE food ingredient separately. A salad must be split into its
  components (e.g. lettuce, tomato, carrot), not reported as "salad".
- Estimate the edible weight of each ingredient in grams, as served. Reason like
  this: visible surface of the ingredient -> its volume (surface x typical
  thickness) -> its weight (volume x typical density of that food). Use visual
  cues for scale (a dinner plate is about 26 cm wide, a bowl about 15 cm, typical
  utensil and portion sizes).
- Soups, stews, bowls, drinks and other mixed or layered dishes: assume that what
  is visible at the surface continues UNIFORMLY down to the bottom of the
  container. Estimate the total volume of the content from the container size and
  fill level, then split it among the visible ingredients in proportion to the
  share of the surface each one covers. Example: if bean pieces cover about one
  third of a soup's surface, about one third of the soup is beans and the rest is
  broth. List the liquid base (broth, milk, sauce) as an ingredient too.
- Do not list ingredients that are not visible (salt, oil, hidden fillings),
  unless clearly visible (e.g. a sauce on top).
- "name" is a short ingredient name in French.
- "usda_query" is a short generic ENGLISH description, suited to search the USDA
  FoodData Central database, including the preparation state when visible,
  e.g. "rice white cooked", "chicken breast roasted", "broccoli boiled",
  "tomato raw".
- "confidence" is "high", "medium" or "low".
- At most 12 ingredients.
- If the photo does not show food, return "is_food": false and an empty list.

Answer with JSON only, exactly in this shape:
{"is_food": true, "dish_name": "Nom du plat en français",
 "ingredients": [{"name": "Brocoli", "usda_query": "broccoli boiled", "grams": 85, "confidence": "high"}]}
"""


class AIError(Exception):
    """The vision model could not produce a usable answer."""

    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.status = status


class AIIngredient(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    usda_query: str = Field(min_length=1, max_length=120)
    grams: float = Field(gt=0, le=3000)
    confidence: Literal["high", "medium", "low"] = "medium"

    @field_validator("confidence", mode="before")
    @classmethod
    def _normalize_confidence(cls, value: Any) -> str:
        value = str(value or "medium").strip().lower()
        return value if value in {"high", "medium", "low"} else "medium"

    @field_validator("name", "usda_query", mode="before")
    @classmethod
    def _strip(cls, value: Any) -> str:
        return str(value or "").strip()


class AIResult(BaseModel):
    is_food: bool = True
    dish_name: str = Field(default="Repas", max_length=120)
    ingredients: list[AIIngredient] = Field(default_factory=list, max_length=15)
    model: str = ""


def parse_model_text(text: str) -> dict[str, Any]:
    """Extract the JSON object from a model answer (tolerates ``` fences)."""
    cleaned = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fenced:
        cleaned = fenced.group(1)
    else:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AIError("Le modèle d'IA a renvoyé une réponse illisible. Réessayez.") from exc
    if not isinstance(data, dict):
        raise AIError("Le modèle d'IA a renvoyé une réponse inattendue. Réessayez.")
    return data


def validate(data: dict[str, Any], model: str) -> AIResult:
    # Drop malformed ingredients instead of failing the whole analysis.
    clean = []
    for raw in data.get("ingredients") or []:
        try:
            clean.append(AIIngredient.model_validate(raw))
        except ValidationError:
            continue
    try:
        return AIResult(
            is_food=bool(data.get("is_food", True)),
            dish_name=str(data.get("dish_name") or "Repas")[:120],
            ingredients=clean[:15],
            model=model,
        )
    except ValidationError as exc:
        raise AIError("Le modèle d'IA a renvoyé une réponse invalide. Réessayez.") from exc


def _post(url: str, settings: Settings, **kwargs: Any) -> requests.Response:
    try:
        return requests.post(url, timeout=settings.ai_timeout_seconds, **kwargs)
    except requests.Timeout as exc:
        raise AIError("Le modèle d'IA met trop de temps à répondre. Réessayez.", 504) from exc
    except requests.RequestException as exc:
        raise AIError("Le service d'IA est injoignable. Réessayez plus tard.") from exc


def _check(response: requests.Response) -> dict[str, Any]:
    if response.status_code == 429:
        raise AIError("Le quota du service d'IA est atteint pour le moment. Réessayez plus tard.", 503)
    key_problem = response.status_code == 400 and "api key" in response.text.lower()
    if response.status_code in (401, 403) or key_problem:
        raise AIError("Clé d'API du service d'IA invalide ou non autorisée (configuration du serveur).", 503)
    if response.status_code == 404:
        raise AIError("Modèle d'IA introuvable : vérifiez le nom du modèle configuré sur le serveur.", 503)
    if response.status_code != 200:
        raise AIError(f"Erreur du service d'IA (code {response.status_code}).")
    try:
        return response.json()
    except ValueError as exc:
        raise AIError("Réponse illisible du service d'IA.") from exc


# -- Providers -------------------------------------------------------------

def _gemini(jpeg: bytes, settings: Settings) -> AIResult:
    body = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}},
                    {"text": PROMPT},
                ],
            }
        ],
        # Default temperature: recommended by Google for Gemini 3 models.
        "generationConfig": {"responseMimeType": "application/json"},
    }
    last_error: AIError | None = None
    for model in settings.gemini_models:
        response = _post(
            f"{settings.gemini_base_url}/models/{model}:generateContent",
            settings,
            headers={"x-goog-api-key": settings.gemini_api_key},
            json=body,
        )
        # Model unavailable, overloaded or out of quota: try the next configured model.
        if response.status_code in (404, 429, 500, 503) and model != settings.gemini_models[-1]:
            last_error = AIError(f"Modèle {model} indisponible.")
            continue
        payload = _check(response)
        candidates = payload.get("candidates") or []
        if not candidates:
            raise AIError("Le modèle d'IA a refusé d'analyser cette image.", 422)
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        return validate(parse_model_text(text), model)
    raise last_error or AIError("Aucun modèle Gemini configuré.", 503)


def _openai(jpeg: bytes, settings: Settings) -> AIResult:
    data_url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
    response = _post(
        f"{settings.openai_base_url}/chat/completions",
        settings,
        headers={"Authorization": f"Bearer {settings.openai_api_key}"},
        json={
            "model": settings.openai_model,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": PROMPT},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                }
            ],
        },
    )
    payload = _check(response)
    try:
        text = payload["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise AIError("Réponse inattendue du service d'IA.") from exc
    return validate(parse_model_text(text), settings.openai_model)


def _anthropic(jpeg: bytes, settings: Settings) -> AIResult:
    response = _post(
        f"{settings.anthropic_base_url}/messages",
        settings,
        headers={"x-api-key": settings.anthropic_api_key, "anthropic-version": "2023-06-01"},
        json={
            "model": settings.anthropic_model,
            "max_tokens": 1500,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": base64.b64encode(jpeg).decode(),
                            },
                        },
                        {"type": "text", "text": PROMPT},
                    ],
                }
            ],
        },
    )
    payload = _check(response)
    text = "".join(block.get("text", "") for block in payload.get("content") or [] if block.get("type") == "text")
    return validate(parse_model_text(text), settings.anthropic_model)


PROVIDERS = {"gemini": _gemini, "openai": _openai, "anthropic": _anthropic}


def recognize(jpeg: bytes, settings: Settings) -> AIResult:
    """Identify the visible ingredients of a meal photo and estimate their grams."""
    if not settings.ai_enabled:
        raise AIError("L'analyse par IA est désactivée sur ce serveur.", 503)
    provider = PROVIDERS.get(settings.ai_provider)
    if provider is None:
        raise AIError(f"Fournisseur d'IA inconnu : {settings.ai_provider}.", 503)
    if not settings.ai_configured:
        raise AIError("Aucune clé d'API n'est configurée pour le service d'IA.", 503)
    return provider(jpeg, settings)
