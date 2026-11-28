import pytest

from app import nutrition
from app.nutrition import Per100g


def test_scale_is_proportional_to_weight():
    rice = Per100g(kcal=130, protein=2.7, carbs=28.2, fat=0.3)
    assert nutrition.scale(rice, 150) == {"kcal": 195.0, "protein": 4.1, "carbs": 42.3, "fat": 0.4}


def test_scale_zero_grams_gives_zero():
    assert nutrition.scale(Per100g(100, 1, 1, 1), 0) == {"kcal": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}


def test_missing_usda_value_stays_missing():
    food = Per100g(kcal=50, protein=None, carbs=10, fat=None)
    result = nutrition.scale(food, 200)
    assert result["kcal"] == 100.0
    assert result["protein"] is None and result["fat"] is None


def test_negative_weight_is_rejected():
    with pytest.raises(ValueError):
        nutrition.scale(Per100g(100, 1, 1, 1), -5)


def test_totals_skip_unmatched_items_and_count_them():
    items = [
        {"kcal": 195.0, "protein": 4.1, "carbs": 42.3, "fat": 0.4},
        {"kcal": 198.0, "protein": 37.2, "carbs": 0.0, "fat": 4.3},
        {"kcal": None, "protein": None, "carbs": None, "fat": None},
    ]
    totals = nutrition.totals(items)
    assert totals["kcal"] == 393.0
    assert totals["protein"] == 41.3
    assert totals["unmatched_items"] == 1


def test_remaining_and_progress():
    assert nutrition.remaining(2000, 1500) == 500
    assert nutrition.remaining(2000, 2300) == -300
    assert nutrition.progress(2000, 500) == 0.25
    assert nutrition.progress(0, 500) == 0.0
