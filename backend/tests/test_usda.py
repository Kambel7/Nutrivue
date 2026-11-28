import pytest

from app.db import Database
from app.usda import UsdaClient, UsdaError, parse_food, rank

from .conftest import nutrient, usda_food


def test_parse_food_reads_values_per_100g():
    food = parse_food(usda_food(2001, "Chicken, breast, roasted", "SR Legacy", 165, 31.0, 0.0, 3.6))
    assert food is not None
    assert (food.kcal, food.protein, food.carbs, food.fat) == (165, 31.0, 0.0, 3.6)


def test_parse_food_ignores_kilojoules():
    raw = {
        "fdcId": 1,
        "description": "Apple, raw",
        "dataType": "SR Legacy",
        "foodNutrients": [nutrient(1062, "268", "Energy", "KJ", 218), nutrient(1008, "208", "Energy", "KCAL", 52)],
    }
    assert parse_food(raw).kcal == 52


def test_parse_food_uses_atwater_energy_for_foundation_foods():
    raw = {
        "fdcId": 2,
        "description": "Carrots, baby, raw",
        "dataType": "Foundation",
        "foodNutrients": [
            nutrient(2047, "957", "Energy (Atwater General Factors)", "KCAL", 35),
            nutrient(1003, "203", "Protein", "G", 0.8),
        ],
    }
    food = parse_food(raw)
    assert food.kcal == 35 and food.protein == 0.8
    assert food.fat is None  # not in the record: not invented


def test_parse_food_without_energy_is_rejected():
    raw = {"fdcId": 3, "description": "Water", "dataType": "SR Legacy", "foodNutrients": []}
    assert parse_food(raw) is None


def test_ranking_prefers_matching_preparation_state():
    raw = [
        usda_food(3001, "Broccoli, raw", "SR Legacy", 34, 2.8, 6.6, 0.4),
        usda_food(3002, "Broccoli, cooked, boiled, drained, without salt", "SR Legacy", 35, 2.4, 7.2, 0.4),
    ]
    assert rank("broccoli boiled", raw)[0].fdc_id == 3002
    assert rank("broccoli raw", raw)[0].fdc_id == 3001


def test_search_is_cached_in_memory_and_database(settings, upstream):
    db = Database(settings)
    db.init_schema()
    client = UsdaClient(settings, db)
    first = client.search("rice white cooked")
    assert first[0].fdc_id == 1002
    client.search("rice white cooked")
    assert len(upstream.usda_calls) == 1

    # A new client (e.g. after a server restart) uses the database cache.
    fresh = UsdaClient(settings, db)
    assert fresh.search("Rice, white, cooked")[0].fdc_id == 1002
    assert len(upstream.usda_calls) == 1
    assert fresh.get_food(1002).kcal == 130


def test_usda_errors_are_reported(settings, upstream):
    db = Database(settings)
    db.init_schema()
    upstream.usda_status = 429
    with pytest.raises(UsdaError):
        UsdaClient(settings, db).search("chicken")


def test_cache_write_failure_does_not_fail_the_search(settings, upstream, monkeypatch):
    db = Database(settings)
    db.init_schema()
    client = UsdaClient(settings, db)

    def broken(*args, **kwargs):
        raise RuntimeError("deadlock detected")

    monkeypatch.setattr(client, "_store_search", broken)
    foods = client.search("chicken breast roasted")
    assert foods[0].fdc_id == 2001
    # The food stays usable for saving a meal (memory cache).
    assert client.get_food(2001).kcal == 165
