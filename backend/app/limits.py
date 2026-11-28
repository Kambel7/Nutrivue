"""Cost and abuse controls.

1. Daily AI analysis quotas, stored in the database so they survive restarts:
   per visitor, per IP address and for the whole server.
2. A simple per-IP request rate limit (requests per minute), kept in memory.

Days are counted in UTC (the counters reset at 00:00 UTC, 19:00 in Ottawa
during winter).
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

from .config import Settings
from .db import Database


class QuotaExceeded(Exception):
    def __init__(self, message: str, scope: str) -> None:
        super().__init__(message)
        self.scope = scope


def utc_day() -> str:
    return datetime.now(timezone.utc).date().isoformat()


class UsageLimiter:
    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings = settings
        self.db = db

    def _scopes(self, visitor_id: str, ip: str, demo: bool) -> list[tuple[str, int, str]]:
        s = self.settings
        scopes = [
            (
                "global",
                s.analysis_limit_global,
                "Le nombre maximal d'analyses du serveur est atteint pour aujourd'hui. "
                "Le journal reste utilisable ; réessayez demain.",
            )
        ]
        if not demo:
            scopes.append(
                (
                    f"visitor:{visitor_id}",
                    s.analysis_limit_per_visitor,
                    f"Vous avez utilisé vos {s.analysis_limit_per_visitor} analyses du jour. "
                    "Le journal reste utilisable ; réessayez demain.",
                )
            )
            scopes.append(
                (
                    f"ip:{ip}",
                    s.analysis_limit_per_ip,
                    "La limite d'analyses de ce réseau est atteinte pour aujourd'hui. "
                    "Le journal reste utilisable ; réessayez demain.",
                )
            )
        return scopes

    def consume(self, visitor_id: str, ip: str, demo: bool = False) -> None:
        """Count one analysis, or raise QuotaExceeded without counting anything."""
        day = utc_day()
        with self.db.connect() as conn:
            for scope, limit, message in self._scopes(visitor_id, ip, demo):
                row = conn.fetchone(
                    "INSERT INTO usage_counters (day, scope, count) VALUES (%(day)s, %(scope)s, 1) "
                    "ON CONFLICT (day, scope) DO UPDATE SET count = usage_counters.count + 1 "
                    "RETURNING count",
                    {"day": day, "scope": scope},
                )
                if row is None or row["count"] > limit:
                    # Raising rolls back the whole transaction: nothing is counted.
                    raise QuotaExceeded(message, scope)

    def refund(self, visitor_id: str, ip: str, demo: bool = False) -> None:
        """Give the analysis back when the AI service failed."""
        day = utc_day()
        with self.db.connect() as conn:
            for scope, _, _ in self._scopes(visitor_id, ip, demo):
                conn.execute(
                    "UPDATE usage_counters SET count = count - 1 "
                    "WHERE day = %(day)s AND scope = %(scope)s AND count > 0",
                    {"day": day, "scope": scope},
                )

    def remaining_for_visitor(self, visitor_id: str) -> int:
        with self.db.connect() as conn:
            row = conn.fetchone(
                "SELECT count FROM usage_counters WHERE day = %(day)s AND scope = %(scope)s",
                {"day": utc_day(), "scope": f"visitor:{visitor_id}"},
            )
        used = row["count"] if row else 0
        return max(self.settings.analysis_limit_per_visitor - used, 0)


class RateLimiter:
    """Sliding one-minute window per client IP (single server instance)."""

    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        if self.per_minute <= 0:
            return True
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > 60:
                hits.popleft()
            if len(hits) >= self.per_minute:
                return False
            hits.append(now)
            if len(self._hits) > 10_000:  # keep memory bounded
                for stale in [k for k, v in self._hits.items() if not v]:
                    del self._hits[stale]
            return True
