"""Small database layer that works with PostgreSQL (Neon) and SQLite.

Queries are written once, with `%(name)s` placeholders (the psycopg style).
For SQLite, placeholders are converted to `:name`. The SQL itself sticks to
features both engines support (TEXT ids, ON CONFLICT upserts, RETURNING).

A new connection is opened per unit of work. This is simple and robust with
Neon, whose compute can sleep between requests and drop idle connections.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

from .config import Settings

_PLACEHOLDER = re.compile(r"%\((\w+)\)s")

SCHEMA = """
CREATE TABLE IF NOT EXISTS goals (
    visitor_id  TEXT PRIMARY KEY,
    kcal        DOUBLE PRECISION NOT NULL,
    protein     DOUBLE PRECISION NOT NULL,
    carbs       DOUBLE PRECISION NOT NULL,
    fat         DOUBLE PRECISION NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS images (
    id          TEXT PRIMARY KEY,
    visitor_id  TEXT NOT NULL,
    meal_id     TEXT,
    jpeg        {BLOB} NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_images_meal ON images (meal_id);

CREATE TABLE IF NOT EXISTS meals (
    id          TEXT PRIMARY KEY,
    visitor_id  TEXT NOT NULL,
    meal_date   TEXT NOT NULL,
    meal_time   TEXT NOT NULL,
    category    TEXT NOT NULL,
    name        TEXT NOT NULL,
    image_id    TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_meals_visitor_date ON meals (visitor_id, meal_date);

CREATE TABLE IF NOT EXISTS meal_items (
    id                TEXT PRIMARY KEY,
    meal_id           TEXT NOT NULL,
    position          INTEGER NOT NULL,
    name              TEXT NOT NULL,
    source            TEXT NOT NULL,
    fdc_id            INTEGER,
    usda_description  TEXT,
    grams             DOUBLE PRECISION NOT NULL,
    ai_grams          DOUBLE PRECISION,
    kcal              DOUBLE PRECISION,
    protein           DOUBLE PRECISION,
    carbs             DOUBLE PRECISION,
    fat               DOUBLE PRECISION
);
CREATE INDEX IF NOT EXISTS idx_meal_items_meal ON meal_items (meal_id);

CREATE TABLE IF NOT EXISTS usda_foods (
    fdc_id       INTEGER PRIMARY KEY,
    description  TEXT NOT NULL,
    data_type    TEXT NOT NULL,
    kcal         DOUBLE PRECISION NOT NULL,
    protein      DOUBLE PRECISION,
    carbs        DOUBLE PRECISION,
    fat          DOUBLE PRECISION,
    fetched_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS usda_searches (
    query       TEXT PRIMARY KEY,
    fdc_ids     TEXT NOT NULL,
    fetched_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS usage_counters (
    day    TEXT NOT NULL,
    scope  TEXT NOT NULL,
    count  INTEGER NOT NULL,
    PRIMARY KEY (day, scope)
);
"""


class Connection:
    """Thin wrapper giving both engines the same three methods."""

    def __init__(self, raw: Any, postgres: bool) -> None:
        self._raw = raw
        self._postgres = postgres

    def _sql(self, sql: str) -> str:
        return sql if self._postgres else _PLACEHOLDER.sub(r":\1", sql)

    def execute(self, sql: str, params: dict[str, Any] | None = None) -> None:
        self._raw.execute(self._sql(sql), params or {})

    def fetchone(self, sql: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        row = self._raw.execute(self._sql(sql), params or {}).fetchone()
        return dict(row) if row is not None else None

    def fetchall(self, sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        rows = self._raw.execute(self._sql(sql), params or {}).fetchall()
        return [dict(row) for row in rows]


class Database:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.postgres = settings.uses_postgres

    @contextmanager
    def connect(self) -> Iterator[Connection]:
        """Open a connection, commit on success, roll back on error."""
        if self.postgres:
            import psycopg  # imported lazily: not needed for local SQLite
            from psycopg.rows import dict_row

            # prepare_threshold=None: no server-side prepared statements, which
            # keeps the connection compatible with Neon's pooled endpoint.
            raw = psycopg.connect(
                self.settings.database_url,
                row_factory=dict_row,
                prepare_threshold=None,
                connect_timeout=15,
            )
        else:
            raw = sqlite3.connect(self.settings.sqlite_path, timeout=10)
            raw.row_factory = sqlite3.Row
        try:
            yield Connection(raw, self.postgres)
            raw.commit()
        except Exception:
            try:
                raw.rollback()
            except Exception:  # noqa: BLE001 - keep the original error (e.g. connection lost)
                pass
            raise
        finally:
            raw.close()

    def init_schema(self) -> None:
        blob = "BYTEA" if self.postgres else "BLOB"
        statements = [s.strip() for s in SCHEMA.replace("{BLOB}", blob).split(";") if s.strip()]
        with self.connect() as conn:
            for statement in statements:
                conn.execute(statement)

    def ping(self) -> bool:
        with self.connect() as conn:
            return conn.fetchone("SELECT 1 AS ok") is not None
