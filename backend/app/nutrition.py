"""Nutritional calculations (pure functions, no I/O).

USDA FoodData Central gives nutrient values per 100 g of food. A portion's
values are therefore `value_per_100g * grams / 100`. A missing USDA value
stays missing (None): we never fill it in with a guess.
"""

from __future__ import annotations

from dataclasses import dataclass

NUTRIENTS = ("kcal", "protein", "carbs", "fat")


@dataclass(frozen=True)
class Per100g:
    kcal: float
    protein: float | None
    carbs: float | None
    fat: float | None


def scale(per100: Per100g, grams: float) -> dict[str, float | None]:
    """Nutrients for `grams` of a food, rounded for display."""
    if grams < 0:
        raise ValueError("grams must be >= 0")
    factor = grams / 100.0
    result: dict[str, float | None] = {}
    for name in NUTRIENTS:
        value = getattr(per100, name)
        result[name] = None if value is None else round(value * factor, 1)
    return result


def totals(items: list[dict]) -> dict[str, float | int]:
    """Sum the nutrients of several items.

    Items without nutrition data (no USDA match) are skipped and counted in
    `unmatched_items`, so the interface can say the total is partial.
    """
    summed = {name: 0.0 for name in NUTRIENTS}
    unmatched = 0
    for item in items:
        if item.get("kcal") is None:
            unmatched += 1
            continue
        for name in NUTRIENTS:
            value = item.get(name)
            if value is not None:
                summed[name] += value
    result: dict[str, float | int] = {name: round(value, 1) for name, value in summed.items()}
    result["unmatched_items"] = unmatched
    return result


def remaining(goal: float, consumed: float) -> float:
    """What is left to reach a daily goal (negative when exceeded)."""
    return round(goal - consumed, 1)


def progress(goal: float, consumed: float) -> float:
    """Share of the goal reached, as a fraction (0.5 = 50 %)."""
    if goal <= 0:
        return 0.0
    return round(consumed / goal, 3)
