from app.limits import RateLimiter

from .conftest import OTHER_VISITOR, VISITOR, headers

DAY = "2026-11-27"


def analysed_meal(client, meal_photo) -> dict:
    data = client.post("/api/analyze", content=meal_photo, headers=headers()).json()
    return {
        "category": "lunch",
        "date": DAY,
        "time": "12:30",
        "name": data["dish_name"],
        "image_id": data["image_id"],
        "items": [
            {"name": i["name"], "fdc_id": i["fdc_id"], "grams": i["grams"], "source": "ai", "ai_grams": i["ai_grams"]}
            for i in data["items"]
        ],
    }


def test_save_meal_and_daily_summary(client, meal_photo):
    payload = analysed_meal(client, meal_photo)
    saved = client.post("/api/meals", json=payload, headers=headers())
    assert saved.status_code == 201, saved.text
    meal = saved.json()
    assert meal["image_url"].startswith("/api/images/")
    assert meal["totals"]["kcal"] == 421.0

    summary = client.get(f"/api/summary?date={DAY}", headers=headers()).json()
    assert summary["totals"]["kcal"] == 421.0
    assert summary["remaining"]["kcal"] == 2000 - 421.0
    assert len(summary["meals"]) == 1
    # Nothing on another day.
    assert client.get("/api/summary?date=2026-11-28", headers=headers()).json()["meals"] == []


def test_editing_weights_recalculates_on_server(client, meal_photo):
    payload = analysed_meal(client, meal_photo)
    meal = client.post("/api/meals", json=payload, headers=headers()).json()
    payload["items"] = [item for item in payload["items"] if item["name"] == "Riz blanc"]
    payload["items"][0]["grams"] = 200
    payload["items"][0]["kcal"] = 9999  # values sent by the browser are ignored
    updated = client.put(f"/api/meals/{meal['id']}", json=payload, headers=headers()).json()
    assert len(updated["items"]) == 1
    assert updated["items"][0]["kcal"] == 260.0
    assert updated["items"][0]["ai_grams"] == 150
    assert updated["totals"]["kcal"] == 260.0


def test_manual_ingredient_from_usda_search(client):
    foods = client.get("/api/foods/search?q=chicken breast", headers=headers()).json()["foods"]
    assert foods[0]["fdc_id"] == 2001
    payload = {
        "category": "dinner",
        "date": DAY,
        "time": "19:00",
        "name": "Poulet",
        "items": [{"name": "Poulet rôti", "fdc_id": 2001, "grams": 100, "source": "manual"}],
    }
    meal = client.post("/api/meals", json=payload, headers=headers()).json()
    assert meal["totals"]["protein"] == 31.0
    assert meal["image_url"] is None


def test_unknown_usda_food_is_refused(client):
    payload = {
        "category": "snack",
        "date": DAY,
        "time": "15:00",
        "name": "X",
        "items": [{"name": "Inventé", "fdc_id": 999999, "grams": 50}],
    }
    response = client.post("/api/meals", json=payload, headers=headers())
    assert response.status_code == 422


def test_invalid_meal_payloads(client):
    base = {"category": "lunch", "date": DAY, "time": "12:00", "name": "Repas",
            "items": [{"name": "Riz", "fdc_id": None, "grams": 100}]}
    assert client.post("/api/meals", json={**base, "category": "brunch"}, headers=headers()).status_code == 422
    assert client.post("/api/meals", json={**base, "time": "25:00"}, headers=headers()).status_code == 422
    assert client.post("/api/meals", json={**base, "items": []}, headers=headers()).status_code == 422
    assert client.post("/api/meals", json={**base, "date": "2026-02-30"}, headers=headers()).status_code == 422


def test_journals_are_isolated_between_visitors(client, meal_photo):
    meal = client.post("/api/meals", json=analysed_meal(client, meal_photo), headers=headers()).json()
    other = headers(OTHER_VISITOR)
    assert client.get(f"/api/meals/{meal['id']}", headers=other).status_code == 404
    assert client.delete(f"/api/meals/{meal['id']}", headers=other).status_code == 404
    assert client.get(f"/api/meals?date={DAY}", headers=other).json()["meals"] == []
    # The other visitor cannot attach this visitor's photo to their own meal.
    payload = analysed_meal(client, meal_photo)
    stolen = client.post("/api/meals", json=payload, headers=other)
    assert stolen.status_code == 422


def test_delete_meal(client, meal_photo):
    meal = client.post("/api/meals", json=analysed_meal(client, meal_photo), headers=headers()).json()
    assert client.delete(f"/api/meals/{meal['id']}", headers=headers()).status_code == 204
    assert client.get(f"/api/meals/{meal['id']}", headers=headers()).status_code == 404
    assert client.get(f"/api/images/{meal['image_id']}?visitor={VISITOR}").status_code == 404


def test_goals_defaults_update_and_validation(client):
    assert client.get("/api/goals", headers=headers()).json()["kcal"] == 2000
    new = {"kcal": 1800, "protein": 120, "carbs": 180, "fat": 60}
    assert client.put("/api/goals", json=new, headers=headers()).json()["protein"] == 120
    assert client.get(f"/api/summary?date={DAY}", headers=headers()).json()["goals"]["kcal"] == 1800
    assert client.put("/api/goals", json={**new, "kcal": 50}, headers=headers()).status_code == 422
    assert client.get("/api/goals", headers=headers(OTHER_VISITOR)).json()["kcal"] == 2000


def test_rate_limiter_blocks_after_limit():
    limiter = RateLimiter(per_minute=3)
    assert [limiter.allow("1.2.3.4") for _ in range(4)] == [True, True, True, False]
    assert limiter.allow("5.6.7.8")


def test_saved_items_include_values_per_100g(client, meal_photo):
    meal = client.post("/api/meals", json=analysed_meal(client, meal_photo), headers=headers()).json()
    rice = next(i for i in meal["items"] if i["name"] == "Riz blanc")
    assert rice["per100"]["kcal"] == 130
    unknown = next(i for i in meal["items"] if i["name"] == "Sauce mystère")
    assert unknown["per100"] is None and unknown["kcal"] is None


def test_history_of_last_seven_days(client, meal_photo):
    client.post("/api/meals", json=analysed_meal(client, meal_photo), headers=headers())
    data = client.get("/api/history?date=2026-11-28&days=7", headers=headers()).json()
    assert data["goal"] == 2000
    assert [d["date"] for d in data["days"]][0] == "2026-11-22"
    assert len(data["days"]) == 7
    by_day = {d["date"]: d["kcal"] for d in data["days"]}
    assert by_day["2026-11-27"] == 421.0  # meal saved on DAY
    assert by_day["2026-11-28"] == 0.0
    # Other visitors see nothing; invalid ranges are refused.
    other = client.get("/api/history?date=2026-11-28&days=7", headers=headers(OTHER_VISITOR)).json()
    assert all(d["kcal"] == 0 for d in other["days"])
    assert client.get("/api/history?date=2026-11-28&days=90", headers=headers()).status_code == 400
