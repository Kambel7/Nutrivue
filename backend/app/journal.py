"""Daily food journal: meals, goals and daily summaries.

Every query is filtered by `visitor_id`, so each anonymous visitor only ever
sees their own journal. Nutritional values are always (re)calculated on the
server from the cached USDA data, never trusted from the browser.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from . import nutrition
from .db import Connection, Database
from .schemas import DEFAULT_GOALS, GoalsIn, MealIn
from .usda import UsdaClient

CATEGORY_ORDER = {"breakfast": 0, "lunch": 1, "dinner": 2, "snack": 3}


class NotFound(Exception):
    pass


class InvalidMeal(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Journal:
    def __init__(self, db: Database, usda: UsdaClient) -> None:
        self.db = db
        self.usda = usda

    # -- goals ------------------------------------------------------------
    def get_goals(self, visitor_id: str) -> dict[str, float]:
        with self.db.connect() as conn:
            row = conn.fetchone(
                "SELECT kcal, protein, carbs, fat FROM goals WHERE visitor_id = %(v)s", {"v": visitor_id}
            )
        return {k: float(v) for k, v in row.items()} if row else dict(DEFAULT_GOALS)

    def set_goals(self, visitor_id: str, goals: GoalsIn) -> dict[str, float]:
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO goals (visitor_id, kcal, protein, carbs, fat, updated_at) "
                "VALUES (%(v)s, %(kcal)s, %(protein)s, %(carbs)s, %(fat)s, %(now)s) "
                "ON CONFLICT (visitor_id) DO UPDATE SET kcal = excluded.kcal, protein = excluded.protein, "
                "carbs = excluded.carbs, fat = excluded.fat, updated_at = excluded.updated_at",
                {"v": visitor_id, **goals.model_dump(), "now": _now()},
            )
        return self.get_goals(visitor_id)

    # -- images -----------------------------------------------------------
    def store_pending_image(self, visitor_id: str, jpeg: bytes) -> str:
        """Keep the analysed photo until the meal is saved (orphans expire after 24 h)."""
        image_id = uuid.uuid4().hex
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        with self.db.connect() as conn:
            conn.execute(
                "DELETE FROM images WHERE meal_id IS NULL AND created_at < %(cutoff)s", {"cutoff": cutoff}
            )
            conn.execute(
                "INSERT INTO images (id, visitor_id, meal_id, jpeg, created_at) "
                "VALUES (%(id)s, %(v)s, NULL, %(jpeg)s, %(now)s)",
                {"id": image_id, "v": visitor_id, "jpeg": jpeg, "now": _now()},
            )
        return image_id

    def get_image(self, visitor_id: str, image_id: str) -> bytes:
        with self.db.connect() as conn:
            row = conn.fetchone(
                "SELECT jpeg FROM images WHERE id = %(id)s AND visitor_id = %(v)s",
                {"id": image_id, "v": visitor_id},
            )
        if row is None:
            raise NotFound("Image introuvable.")
        return bytes(row["jpeg"])

    # -- meals --------------------------------------------------------------
    def _build_items(self, conn: Connection, meal: MealIn) -> list[dict[str, Any]]:
        items = []
        for position, item in enumerate(meal.items):
            built: dict[str, Any] = {
                "position": position,
                "name": item.name,
                "source": item.source,
                "fdc_id": item.fdc_id,
                "usda_description": None,
                "grams": round(item.grams, 1),
                "ai_grams": item.ai_grams,
                "kcal": None,
                "protein": None,
                "carbs": None,
                "fat": None,
            }
            if item.fdc_id is not None:
                food = self.usda.get_food(item.fdc_id, conn)
                if food is None:
                    raise InvalidMeal(
                        f"Aliment USDA inconnu pour « {item.name} ». Recherchez-le à nouveau."
                    )
                built["usda_description"] = food.description
                built.update(nutrition.scale(food.per100, item.grams))
            items.append(built)
        return items

    def _attach_image(self, conn: Connection, visitor_id: str, meal_id: str, image_id: str | None) -> None:
        if not image_id:
            return
        row = conn.fetchone(
            "SELECT meal_id FROM images WHERE id = %(id)s AND visitor_id = %(v)s",
            {"id": image_id, "v": visitor_id},
        )
        if row is None or row["meal_id"] not in (None, meal_id):
            raise InvalidMeal("Photo introuvable ou expirée. Analysez la photo à nouveau.")
        conn.execute("UPDATE images SET meal_id = %(m)s WHERE id = %(id)s", {"m": meal_id, "id": image_id})

    def _insert_items(self, conn: Connection, meal_id: str, items: list[dict[str, Any]]) -> None:
        for item in items:
            conn.execute(
                "INSERT INTO meal_items (id, meal_id, position, name, source, fdc_id, usda_description, "
                "grams, ai_grams, kcal, protein, carbs, fat) VALUES (%(id)s, %(meal_id)s, %(position)s, "
                "%(name)s, %(source)s, %(fdc_id)s, %(usda_description)s, %(grams)s, %(ai_grams)s, "
                "%(kcal)s, %(protein)s, %(carbs)s, %(fat)s)",
                {"id": uuid.uuid4().hex, "meal_id": meal_id, **item},
            )

    def create_meal(self, visitor_id: str, meal: MealIn) -> dict[str, Any]:
        meal_id = uuid.uuid4().hex
        now = _now()
        with self.db.connect() as conn:
            items = self._build_items(conn, meal)
            self._attach_image(conn, visitor_id, meal_id, meal.image_id)
            conn.execute(
                "INSERT INTO meals (id, visitor_id, meal_date, meal_time, category, name, image_id, "
                "created_at, updated_at) VALUES (%(id)s, %(v)s, %(date)s, %(time)s, %(category)s, "
                "%(name)s, %(image_id)s, %(now)s, %(now)s)",
                {
                    "id": meal_id,
                    "v": visitor_id,
                    "date": meal.date,
                    "time": meal.time,
                    "category": meal.category,
                    "name": meal.name,
                    "image_id": meal.image_id,
                    "now": now,
                },
            )
            self._insert_items(conn, meal_id, items)
        return self.get_meal(visitor_id, meal_id)

    def update_meal(self, visitor_id: str, meal_id: str, meal: MealIn) -> dict[str, Any]:
        with self.db.connect() as conn:
            items = self._build_items(conn, meal)
            existing = conn.fetchone(
                "SELECT image_id FROM meals WHERE id = %(id)s AND visitor_id = %(v)s",
                {"id": meal_id, "v": visitor_id},
            )
            if existing is None:
                raise NotFound("Repas introuvable.")
            image_id = meal.image_id or existing["image_id"]
            if meal.image_id and meal.image_id != existing["image_id"]:
                self._attach_image(conn, visitor_id, meal_id, meal.image_id)
            conn.execute(
                "UPDATE meals SET meal_date = %(date)s, meal_time = %(time)s, category = %(category)s, "
                "name = %(name)s, image_id = %(image_id)s, updated_at = %(now)s "
                "WHERE id = %(id)s AND visitor_id = %(v)s",
                {
                    "date": meal.date,
                    "time": meal.time,
                    "category": meal.category,
                    "name": meal.name,
                    "image_id": image_id,
                    "now": _now(),
                    "id": meal_id,
                    "v": visitor_id,
                },
            )
            conn.execute("DELETE FROM meal_items WHERE meal_id = %(id)s", {"id": meal_id})
            self._insert_items(conn, meal_id, items)
        return self.get_meal(visitor_id, meal_id)

    def delete_meal(self, visitor_id: str, meal_id: str) -> None:
        with self.db.connect() as conn:
            existing = conn.fetchone(
                "SELECT id FROM meals WHERE id = %(id)s AND visitor_id = %(v)s",
                {"id": meal_id, "v": visitor_id},
            )
            if existing is None:
                raise NotFound("Repas introuvable.")
            conn.execute("DELETE FROM meal_items WHERE meal_id = %(id)s", {"id": meal_id})
            conn.execute("DELETE FROM images WHERE meal_id = %(id)s", {"id": meal_id})
            conn.execute("DELETE FROM meals WHERE id = %(id)s", {"id": meal_id})

    def _serialize(self, conn: Connection, visitor_id: str, row: dict[str, Any]) -> dict[str, Any]:
        rows = conn.fetchall(
            "SELECT i.id, i.name, i.source, i.fdc_id, i.usda_description, i.grams, i.ai_grams, "
            "i.kcal, i.protein, i.carbs, i.fat, f.kcal AS f_kcal, f.protein AS f_protein, "
            "f.carbs AS f_carbs, f.fat AS f_fat "
            "FROM meal_items i LEFT JOIN usda_foods f ON f.fdc_id = i.fdc_id "
            "WHERE i.meal_id = %(id)s ORDER BY i.position",
            {"id": row["id"]},
        )
        items = []
        for item in rows:
            per100 = {k: item.pop(f"f_{k}") for k in nutrition.NUTRIENTS}
            # Values per 100 g let the browser recalculate instantly while editing.
            item["per100"] = per100 if per100["kcal"] is not None else None
            items.append(item)
        return {
            "id": row["id"],
            "date": row["meal_date"],
            "time": row["meal_time"],
            "category": row["category"],
            "name": row["name"],
            "image_id": row["image_id"],
            "image_url": f"/api/images/{row['image_id']}?visitor={visitor_id}" if row["image_id"] else None,
            "items": items,
            "totals": nutrition.totals(items),
        }

    def get_meal(self, visitor_id: str, meal_id: str) -> dict[str, Any]:
        with self.db.connect() as conn:
            row = conn.fetchone(
                "SELECT * FROM meals WHERE id = %(id)s AND visitor_id = %(v)s", {"id": meal_id, "v": visitor_id}
            )
            if row is None:
                raise NotFound("Repas introuvable.")
            return self._serialize(conn, visitor_id, row)

    def list_meals(self, visitor_id: str, day: str) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.fetchall(
                "SELECT * FROM meals WHERE visitor_id = %(v)s AND meal_date = %(d)s ORDER BY meal_time",
                {"v": visitor_id, "d": day},
            )
            meals = [self._serialize(conn, visitor_id, row) for row in rows]
        meals.sort(key=lambda m: (m["time"], CATEGORY_ORDER.get(m["category"], 9)))
        return meals

    def summary(self, visitor_id: str, day: str) -> dict[str, Any]:
        meals = self.list_meals(visitor_id, day)
        goals = self.get_goals(visitor_id)
        all_items = [item for meal in meals for item in meal["items"]]
        consumed = nutrition.totals(all_items)
        return {
            "date": day,
            "goals": goals,
            "totals": consumed,
            "remaining": {k: nutrition.remaining(goals[k], consumed[k]) for k in nutrition.NUTRIENTS},
            "progress": {k: nutrition.progress(goals[k], consumed[k]) for k in nutrition.NUTRIENTS},
            "meals": meals,
        }

    def history(self, visitor_id: str, end: str, days: int = 7) -> dict[str, Any]:
        """Calories per day for the `days` days ending on `end` (days without meals count 0)."""
        end_day = date.fromisoformat(end)
        start_day = end_day - timedelta(days=days - 1)
        with self.db.connect() as conn:
            rows = conn.fetchall(
                "SELECT m.meal_date AS day, SUM(i.kcal) AS kcal FROM meals m "
                "JOIN meal_items i ON i.meal_id = m.id "
                "WHERE m.visitor_id = %(v)s AND m.meal_date >= %(start)s AND m.meal_date <= %(end)s "
                "GROUP BY m.meal_date",
                {"v": visitor_id, "start": start_day.isoformat(), "end": end_day.isoformat()},
            )
        by_day = {row["day"]: round(float(row["kcal"] or 0), 1) for row in rows}
        series = []
        for offset in range(days):
            day = (start_day + timedelta(days=offset)).isoformat()
            series.append({"date": day, "kcal": by_day.get(day, 0.0)})
        return {"goal": self.get_goals(visitor_id)["kcal"], "days": series}
