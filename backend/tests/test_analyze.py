import pytest

from .conftest import OTHER_VISITOR, VISITOR, headers


def test_full_analysis_uses_usda_for_nutrition(client, meal_photo):
    response = client.post("/api/analyze", content=meal_photo, headers=headers())
    assert response.status_code == 200, response.text
    data = response.json()
    items = {item["name"]: item for item in data["items"]}

    rice = items["Riz blanc"]
    assert rice["fdc_id"] == 1002  # cooked rice, not raw rice
    assert rice["grams"] == 150
    assert rice["kcal"] == 195.0  # 130 kcal/100 g * 1.5
    assert rice["per100"]["kcal"] == 130

    unknown = items["Sauce mystère"]
    assert unknown["match_status"] == "unmatched"
    assert unknown["kcal"] is None  # no invented values

    assert data["totals"]["unmatched_items"] == 1
    assert data["totals"]["kcal"] == round(195.0 + 198.0 + 28.0, 1)
    assert data["image_id"] and data["remaining_analyses"] == 2
    assert "IA" in data["disclaimer"]


def test_daily_visitor_quota_is_enforced(client, meal_photo):
    for _ in range(3):
        assert client.post("/api/analyze", content=meal_photo, headers=headers()).status_code == 200
    blocked = client.post("/api/analyze", content=meal_photo, headers=headers())
    assert blocked.status_code == 429
    assert "analyses du jour" in blocked.json()["error"]
    # Another visitor still has a quota, and the journal still works.
    assert client.post("/api/analyze", content=meal_photo, headers=headers(OTHER_VISITOR)).status_code == 200
    assert client.get("/api/summary?date=2026-11-27", headers=headers()).status_code == 200


def test_ip_quota_cannot_be_bypassed_with_new_visitor_ids(client, settings, meal_photo):
    settings.analysis_limit_per_ip = 2
    visitors = [f"00000000-0000-4000-8000-00000000000{i}" for i in range(4)]
    codes = [client.post("/api/analyze", content=meal_photo, headers=headers(v)).status_code for v in visitors]
    assert codes == [200, 200, 429, 429]


def test_demo_code_skips_visitor_quota(client, meal_photo):
    for _ in range(5):
        response = client.post("/api/analyze", content=meal_photo, headers=headers(**{"X-Demo-Code": "demo-123"}))
        assert response.status_code == 200
        assert response.json()["remaining_analyses"] is None


def test_failed_ai_call_is_not_counted(client, upstream, meal_photo):
    upstream.ai_status.update({"model-a": 500, "model-b": 500})
    assert client.post("/api/analyze", content=meal_photo, headers=headers()).status_code == 502
    assert client.get("/api/usage", headers=headers()).json()["remaining_analyses"] == 3


def test_not_food_photo(client, upstream, meal_photo):
    upstream.ai_answer = {"is_food": False, "ingredients": []}
    response = client.post("/api/analyze", content=meal_photo, headers=headers())
    assert response.status_code == 422
    assert "Aucun aliment" in response.json()["error"]


def test_invalid_and_oversized_images_are_rejected_before_any_ai_call(client, settings, upstream):
    assert client.post("/api/analyze", content=b"not an image", headers=headers()).status_code == 400
    settings.max_upload_mb = 1
    big = b"\xff" * 1_500_000
    response = client.post("/api/analyze", content=big, headers=headers())
    assert response.status_code == 400
    assert "volumineuse" in response.json()["error"]
    assert upstream.ai_calls == []


def test_usda_outage_does_not_invent_values(client, upstream, meal_photo):
    upstream.usda_status = 503
    data = client.post("/api/analyze", content=meal_photo, headers=headers()).json()
    assert all(item["match_status"] == "usda_error" for item in data["items"])
    assert all(item["kcal"] is None for item in data["items"])
    assert data["items"][0]["match_error"].startswith("Erreur du service USDA")


def test_usda_demo_key_limit_is_explained(client, settings, upstream, meal_photo):
    settings.usda_api_key = "DEMO_KEY"
    upstream.usda_status = 429
    data = client.post("/api/analyze", content=meal_photo, headers=headers()).json()
    assert "DEMO_KEY" in data["items"][0]["match_error"]


def test_visitor_id_is_required(client, meal_photo):
    response = client.post("/api/analyze", content=meal_photo, headers={"Content-Type": "image/jpeg"})
    assert response.status_code == 400


def test_analysed_image_is_private(client, meal_photo):
    data = client.post("/api/analyze", content=meal_photo, headers=headers()).json()
    image_id = data["image_id"]
    assert client.get(f"/api/images/{image_id}?visitor={VISITOR}").status_code == 200
    assert client.get(f"/api/images/{image_id}?visitor={OTHER_VISITOR}").status_code == 404


def test_visitor_quota_error_says_which_limit(client, meal_photo):
    for _ in range(3):
        client.post("/api/analyze", content=meal_photo, headers=headers())
    body = client.post("/api/analyze", content=meal_photo, headers=headers()).json()
    assert body["scope"] == "visitor"


@pytest.mark.filterwarnings("ignore::PIL.Image.DecompressionBombWarning")
def test_decompression_bomb_is_rejected(client, upstream):
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("1", (8000, 6000)).save(buffer, format="PNG")  # 48 MP, tiny file
    response = client.post("/api/analyze", content=buffer.getvalue(), headers=headers())
    assert response.status_code == 400
    assert upstream.ai_calls == []


def test_unexpected_errors_keep_cors_headers(client, monkeypatch):
    from app import journal as journal_module

    def boom(*args, **kwargs):
        raise RuntimeError("database exploded")

    monkeypatch.setattr(journal_module.Journal, "summary", boom)
    response = client.get(
        "/api/summary?date=2026-11-27",
        headers={**headers(), "Origin": "http://localhost:5173"},
    )
    assert response.status_code == 500
    assert response.json()["error"].startswith("Erreur interne")
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_client_ip_ignores_spoofed_left_forwarded_entry():
    from starlette.requests import Request

    from app.main import client_ip

    scope = {"type": "http", "headers": [(b"x-forwarded-for", b"1.1.1.1, 203.0.113.7")], "client": ("10.0.0.1", 1)}
    assert client_ip(Request(scope)) == "203.0.113.7"
