"""USDA FoodData Central client with matching and caching.

- Searches Foundation, SR Legacy and Survey (FNDDS) foods (values per 100 g).
- Ranks results against the query and keeps only foods with an energy value.
- Caches searches and foods in the database (survives restarts) and in
  memory (fast), to stay well below the USDA rate limits.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

import requests

from .config import Settings
from .db import Connection, Database
from .nutrition import Per100g

log = logging.getLogger("food_journal.usda")

# Sent in a POST body: USDA rejects "Survey (FNDDS)" in a GET query string (HTTP 400).
DATA_TYPES = ["Foundation", "SR Legacy", "Survey (FNDDS)"]
DATA_TYPE_BONUS = {"SR Legacy": 0.15, "Foundation": 0.15, "Survey (FNDDS)": 0.05}

# USDA nutrient ids (search results) and legacy nutrient numbers, in order of
# preference. Energy for Foundation foods is often only given as Atwater
# energy (2047/2048) instead of 1008.
NUTRIENT_KEYS: dict[str, tuple[tuple[int, ...], tuple[str, ...]]] = {
    "kcal": ((1008, 2048, 2047), ("208", "958", "957")),
    "protein": ((1003,), ("203",)),
    "fat": ((1004,), ("204",)),
    "carbs": ((1005, 1050), ("205", "205.2")),
}

STOPWORDS = {
    "a", "an", "and", "the", "of", "with", "without", "or", "in", "to", "for",
    "from", "on", "nfs", "ns", "as", "food", "type", "made", "fresh",
}


class UsdaError(Exception):
    """The USDA service could not be reached or refused the request."""


@dataclass(frozen=True)
class UsdaFood:
    fdc_id: int
    description: str
    data_type: str
    kcal: float
    protein: float | None
    carbs: float | None
    fat: float | None

    @property
    def per100(self) -> Per100g:
        return Per100g(self.kcal, self.protein, self.carbs, self.fat)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def normalize_query(query: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", query.lower()))[:120]


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z]+", text.lower())
    tokens = set()
    for word in words:
        if word in STOPWORDS or len(word) < 2:
            continue
        if len(word) > 3 and word.endswith("es") and not word.endswith("ses"):
            word = word[:-2]
        elif len(word) > 3 and word.endswith("s"):
            word = word[:-1]
        tokens.add(word)
    return tokens


def parse_food(raw: dict[str, Any]) -> UsdaFood | None:
    """Turn one search result into a UsdaFood, or None if it has no energy value."""
    by_id: dict[int, float] = {}
    by_number: dict[str, float] = {}
    for nutrient in raw.get("foodNutrients") or []:
        value = nutrient.get("value", nutrient.get("amount"))
        if not isinstance(value, (int, float)):
            continue
        unit = str(nutrient.get("unitName", "")).upper()
        nutrient_id = nutrient.get("nutrientId")
        number = str(nutrient.get("nutrientNumber", ""))
        if nutrient_id in NUTRIENT_KEYS["kcal"][0] or number in NUTRIENT_KEYS["kcal"][1]:
            if unit and unit != "KCAL":
                continue  # skip kJ rows
        if isinstance(nutrient_id, int):
            by_id[nutrient_id] = float(value)
        if number:
            by_number[number] = float(value)

    values: dict[str, float | None] = {}
    for name, (ids, numbers) in NUTRIENT_KEYS.items():
        found = next((by_id[i] for i in ids if i in by_id), None)
        if found is None:
            found = next((by_number[n] for n in numbers if n in by_number), None)
        values[name] = found

    fdc_id = raw.get("fdcId")
    description = raw.get("description")
    if values["kcal"] is None or not isinstance(fdc_id, int) or not description:
        return None
    return UsdaFood(
        fdc_id=fdc_id,
        description=str(description),
        data_type=str(raw.get("dataType", "")),
        kcal=round(values["kcal"], 2),
        protein=None if values["protein"] is None else round(values["protein"], 2),
        carbs=None if values["carbs"] is None else round(values["carbs"], 2),
        fat=None if values["fat"] is None else round(values["fat"], 2),
    )


def score(query: str, food: UsdaFood, usda_rank: int) -> float:
    """How well a USDA food matches the query (higher is better)."""
    query_tokens = _tokens(query)
    desc_tokens = _tokens(food.description)
    if not query_tokens:
        return 0.0
    coverage = len(query_tokens & desc_tokens) / len(query_tokens)
    head = _tokens(food.description.split(",")[0])
    head_bonus = 0.3 if head & query_tokens else 0.0
    extra_words = len(desc_tokens - query_tokens)
    return (
        coverage
        + head_bonus
        + DATA_TYPE_BONUS.get(food.data_type, 0.0)
        - min(extra_words, 10) * 0.02
        - usda_rank * 0.01
    )


def rank(query: str, raw_foods: list[dict[str, Any]]) -> list[UsdaFood]:
    parsed = [(i, parse_food(raw)) for i, raw in enumerate(raw_foods)]
    foods = [(i, food) for i, food in parsed if food is not None]
    foods.sort(key=lambda pair: score(query, pair[1], pair[0]), reverse=True)
    unique: dict[int, UsdaFood] = {}
    for _, food in foods:
        unique.setdefault(food.fdc_id, food)
    return list(unique.values())


class UsdaClient:
    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings = settings
        self.db = db
        self._memory: dict[str, list[UsdaFood]] = {}
        self._foods: dict[int, UsdaFood] = {}
        self._lock = threading.Lock()
        # Cache writes happen one at a time. Analyses match several ingredients in
        # parallel; concurrent upserts of the same foods could otherwise deadlock
        # in PostgreSQL.
        self._write_lock = threading.Lock()

    # -- public API -------------------------------------------------------
    def search(self, query: str, limit: int = 6) -> list[UsdaFood]:
        key = normalize_query(query)
        if not key:
            return []
        with self._lock:
            if key in self._memory:
                return self._memory[key][:limit]
        try:
            foods = self._load_cached_search(key)
        except Exception:  # noqa: BLE001 - the cache is optional
            log.exception("USDA cache read failed for %r", key)
            foods = None
        if foods is None:
            foods = rank(key, self._fetch(key))
            try:
                self._store_search(key, foods)
            except Exception:  # noqa: BLE001 - a cache failure must not fail the analysis
                log.exception("USDA cache write failed for %r", key)
        with self._lock:
            self._memory[key] = foods
            for food in foods:
                self._foods[food.fdc_id] = food
        return foods[:limit]

    def get_food(self, fdc_id: int, conn: Connection | None = None) -> UsdaFood | None:
        """A food previously returned by a search (memory first, then database)."""
        with self._lock:
            if fdc_id in self._foods:
                return self._foods[fdc_id]
        sql = (
            "SELECT fdc_id, description, data_type, kcal, protein, carbs, fat "
            "FROM usda_foods WHERE fdc_id = %(fdc_id)s"
        )
        if conn is not None:
            row = conn.fetchone(sql, {"fdc_id": fdc_id})
        else:
            with self.db.connect() as own:
                row = own.fetchone(sql, {"fdc_id": fdc_id})
        return UsdaFood(**row) if row else None

    # -- internals --------------------------------------------------------
    def _fetch(self, query: str) -> list[dict[str, Any]]:
        try:
            response = requests.post(
                f"{self.settings.usda_base_url}/foods/search",
                params={"api_key": self.settings.usda_api_key},
                json={"query": query, "dataType": DATA_TYPES, "pageSize": 15},
                timeout=self.settings.usda_timeout_seconds,
            )
        except requests.RequestException as exc:
            log.warning("USDA unreachable: %s", exc)
            raise UsdaError("Le service USDA est injoignable.") from exc
        if response.status_code != 200:
            # Shown in the server terminal to make problems easy to diagnose.
            log.warning("USDA search failed (HTTP %s): %s", response.status_code, response.text[:200])
        if response.status_code == 429:
            if self.settings.usda_api_key == "DEMO_KEY":
                raise UsdaError(
                    "Limite de la clé USDA de démonstration (DEMO_KEY) atteinte : configurez une clé USDA "
                    "gratuite (USDA_API_KEY)."
                )
            raise UsdaError("Limite de requêtes USDA atteinte. Réessayez dans une heure.")
        if response.status_code == 403:
            raise UsdaError("Clé USDA invalide ou non autorisée (USDA_API_KEY).")
        if response.status_code != 200:
            raise UsdaError(f"Erreur du service USDA (code {response.status_code}).")
        try:
            return list(response.json().get("foods") or [])
        except ValueError as exc:
            raise UsdaError("Réponse USDA illisible.") from exc

    def _load_cached_search(self, key: str) -> list[UsdaFood] | None:
        with self.db.connect() as conn:
            row = conn.fetchone(
                "SELECT fdc_ids FROM usda_searches WHERE query = %(query)s", {"query": key}
            )
            if row is None:
                return None
            ids = json.loads(row["fdc_ids"])
            foods = []
            for fdc_id in ids:
                food_row = conn.fetchone(
                    "SELECT fdc_id, description, data_type, kcal, protein, carbs, fat "
                    "FROM usda_foods WHERE fdc_id = %(fdc_id)s",
                    {"fdc_id": fdc_id},
                )
                if food_row:
                    foods.append(UsdaFood(**food_row))
        return foods

    def _store_search(self, key: str, foods: list[UsdaFood]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self.db.connect() as conn:
            # Always lock rows in the same order (by id) to avoid deadlocks.
            for food in sorted(foods, key=lambda f: f.fdc_id):
                conn.execute(
                    "INSERT INTO usda_foods (fdc_id, description, data_type, kcal, protein, carbs, fat, fetched_at) "
                    "VALUES (%(fdc_id)s, %(description)s, %(data_type)s, %(kcal)s, %(protein)s, %(carbs)s, %(fat)s, %(now)s) "
                    "ON CONFLICT (fdc_id) DO UPDATE SET description = excluded.description, "
                    "data_type = excluded.data_type, kcal = excluded.kcal, protein = excluded.protein, "
                    "carbs = excluded.carbs, fat = excluded.fat, fetched_at = excluded.fetched_at",
                    {**food.to_dict(), "now": now},
                )
            conn.execute(
                "INSERT INTO usda_searches (query, fdc_ids, fetched_at) VALUES (%(query)s, %(ids)s, %(now)s) "
                "ON CONFLICT (query) DO UPDATE SET fdc_ids = excluded.fdc_ids, fetched_at = excluded.fetched_at",
                {"query": key, "ids": json.dumps([f.fdc_id for f in foods]), "now": now},
            )
