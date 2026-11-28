import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "precision_test.py"
spec = importlib.util.spec_from_file_location("precision_test", SCRIPT)
precision = importlib.util.module_from_spec(spec)
spec.loader.exec_module(precision)


def meal(ai_kcal, real_kcals):
    result = precision.MealResult(photo="x.jpg")
    result.real = [precision.RealIngredient("a", "a", 100, kcal=k) for k in real_kcals]
    result.ai_items = [{"grams": 100}]
    result.ai_kcal = ai_kcal
    return result


def test_relative_calorie_error_is_signed():
    assert round(meal(460, [200, 200]).kcal_error, 2) == 0.15
    assert round(meal(300, [400]).kcal_error, 2) == -0.25


def test_meal_without_usda_reference_is_not_compared():
    assert meal(300, [None]).kcal_error is None


def test_summary_counts_meals_within_target():
    summary = precision.summarize([meal(460, [400]), meal(300, [400]), meal(100, [None])])
    assert summary["meals"] == 3 and summary["compared"] == 2
    assert summary["within_target"] == 1  # +15 % yes, -25 % no
    assert round(summary["mean_abs_kcal_error"], 2) == 0.2


def test_csv_accepts_semicolons_and_decimal_commas(tmp_path):
    path = tmp_path / "repas.csv"
    path.write_text("photo;ingredient;usda;grammes\nr1.jpg;Riz;rice cooked;152,5\nr1.jpg;Poulet;chicken;118\n", encoding="utf-8")
    meals = precision.read_csv(path)
    assert [i.grams for i in meals["r1.jpg"]] == [152.5, 118.0]
