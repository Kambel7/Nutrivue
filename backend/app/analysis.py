"""Meal photo analysis: image -> AI ingredients -> USDA nutrition.

Order of operations (cheap checks first, so invalid requests cost nothing):
1. validate and compress the image;
2. count the analysis against the daily quotas;
3. ask the vision model for visible ingredients and estimated grams;
4. match each ingredient to a USDA food and calculate its nutrition;
5. keep a small copy of the photo until the meal is saved.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import ai, images, nutrition
from .ai import AIError, AIIngredient
from .config import Settings
from .journal import Journal
from .limits import UsageLimiter
from .usda import UsdaClient, UsdaError, UsdaFood

DISCLAIMER = (
    "Ingrédients et portions estimés par IA à partir de la photo : vérifiez-les et corrigez-les "
    "au besoin. Valeurs nutritionnelles calculées à partir de USDA FoodData Central."
)


class NotFood(Exception):
    pass


def ingredient_payload(ingredient: AIIngredient, foods: list[UsdaFood] | None, usda_error: str | None) -> dict[str, Any]:
    grams = round(ingredient.grams)
    best = foods[0] if foods else None
    item: dict[str, Any] = {
        "name": ingredient.name,
        "source": "ai",
        "confidence": ingredient.confidence,
        "usda_query": ingredient.usda_query,
        "grams": grams,
        "ai_grams": grams,
        "fdc_id": best.fdc_id if best else None,
        "usda_description": best.description if best else None,
        "per100": None,
        "kcal": None,
        "protein": None,
        "carbs": None,
        "fat": None,
        "match_status": "matched" if best else ("usda_error" if usda_error else "unmatched"),
        "match_error": usda_error,
        "alternatives": [food.to_dict() for food in (foods or [])[:5]],
    }
    if best:
        item["per100"] = {k: getattr(best, k) for k in nutrition.NUTRIENTS}
        item.update(nutrition.scale(best.per100, grams))
    return item


class Analyzer:
    def __init__(self, settings: Settings, usda: UsdaClient, journal: Journal, limiter: UsageLimiter) -> None:
        self.settings = settings
        self.usda = usda
        self.journal = journal
        self.limiter = limiter

    def _match(self, ingredient: AIIngredient) -> tuple[list[UsdaFood] | None, str | None]:
        """USDA foods for an ingredient, or the reason the search failed."""
        try:
            foods = self.usda.search(ingredient.usda_query)
            words = ingredient.usda_query.split()
            if not foods and len(words) > 2:
                foods = self.usda.search(" ".join(words[:2]))
            return foods, None
        except UsdaError as exc:
            return None, str(exc)

    def analyze(self, data: bytes, visitor_id: str, ip: str, demo: bool = False) -> dict[str, Any]:
        ai_jpeg, stored_jpeg = images.prepare(data)
        self.limiter.consume(visitor_id, ip, demo)
        try:
            result = ai.recognize(ai_jpeg, self.settings)
        except AIError:
            self.limiter.refund(visitor_id, ip, demo)
            raise
        if not result.is_food or not result.ingredients:
            raise NotFood("Aucun aliment reconnu sur cette photo. Essayez une photo du repas, prise de plus près.")

        with ThreadPoolExecutor(max_workers=5) as pool:
            matches = list(pool.map(self._match, result.ingredients))
        items = [ingredient_payload(ing, foods, err) for ing, (foods, err) in zip(result.ingredients, matches)]

        image_id = self.journal.store_pending_image(visitor_id, stored_jpeg)
        return {
            "dish_name": result.dish_name,
            "model": result.model,
            "image_id": image_id,
            "image_url": f"/api/images/{image_id}?visitor={visitor_id}",
            "items": items,
            "totals": nutrition.totals(items),
            "remaining_analyses": None if demo else self.limiter.remaining_for_visitor(visitor_id),
            "disclaimer": DISCLAIMER,
        }
