import pytest

from app import ai
from app.ai import AIError


def test_parse_model_text_accepts_code_fences():
    text = 'Voici :\n```json\n{"is_food": true, "ingredients": []}\n```'
    assert ai.parse_model_text(text) == {"is_food": True, "ingredients": []}


def test_parse_model_text_rejects_garbage():
    with pytest.raises(AIError):
        ai.parse_model_text("je ne sais pas")


def test_validate_drops_malformed_ingredients():
    data = {
        "is_food": True,
        "dish_name": "Test",
        "ingredients": [
            {"name": "Riz", "usda_query": "rice cooked", "grams": 150, "confidence": "HIGH"},
            {"name": "Rien", "usda_query": "nothing", "grams": -3},
            {"name": "", "usda_query": "empty", "grams": 10},
            {"name": "Pomme", "usda_query": "apple raw", "grams": "90", "confidence": "unsure"},
        ],
    }
    result = ai.validate(data, "model-x")
    assert [i.name for i in result.ingredients] == ["Riz", "Pomme"]
    assert result.ingredients[0].confidence == "high"
    assert result.ingredients[1].confidence == "medium"
    assert result.ingredients[1].grams == 90


def test_gemini_falls_back_to_next_model(settings, upstream):
    upstream.ai_status["model-a"] = 429
    result = ai.recognize(b"jpeg", settings)
    assert upstream.ai_calls == ["model-a", "model-b"]
    assert result.model == "model-b"
    assert len(result.ingredients) == 4


def test_quota_error_when_all_models_exhausted(settings, upstream):
    upstream.ai_status.update({"model-a": 429, "model-b": 429})
    with pytest.raises(AIError) as excinfo:
        ai.recognize(b"jpeg", settings)
    assert excinfo.value.status == 503  # 429 is reserved for our own quotas


def test_missing_api_key_is_a_clear_error(settings):
    settings.gemini_api_key = ""
    with pytest.raises(AIError) as excinfo:
        ai.recognize(b"jpeg", settings)
    assert excinfo.value.status == 503


def test_kill_switch_disables_ai(settings, upstream):
    settings.ai_enabled = False
    with pytest.raises(AIError):
        ai.recognize(b"jpeg", settings)
    assert upstream.ai_calls == []
