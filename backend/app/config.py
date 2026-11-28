"""Application settings, read once from environment variables.

Every secret (API keys, database URL) comes from the environment so that
nothing sensitive is ever committed to the repository. For local development,
copy `.env.example` to `.env` and fill in the values.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    return int(raw) if raw else default


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def _list(name: str, default: str = "") -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]


@dataclass
class Settings:
    # --- Database -------------------------------------------------------
    # PostgreSQL (Neon) in production; a local SQLite file when unset.
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", "").strip())
    sqlite_path: str = field(
        default_factory=lambda: os.getenv("SQLITE_PATH", str(BACKEND_DIR / "local.db"))
    )

    # --- AI vision model ------------------------------------------------
    ai_provider: str = field(default_factory=lambda: os.getenv("AI_PROVIDER", "gemini").strip().lower())
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    # First model is tried first; the others are fallbacks (quota or availability).
    gemini_models: list[str] = field(
        default_factory=lambda: _list("GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite")
    )
    gemini_base_url: str = field(
        default_factory=lambda: os.getenv(
            "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
        ).rstrip("/")
    )
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", "").strip())
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip())
    openai_base_url: str = field(
        default_factory=lambda: os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    )
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", "").strip())
    anthropic_model: str = field(
        default_factory=lambda: os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001").strip()
    )
    anthropic_base_url: str = field(
        default_factory=lambda: os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1").rstrip("/")
    )
    ai_timeout_seconds: int = field(default_factory=lambda: _int("AI_TIMEOUT_SECONDS", 60))
    # Global kill switch: set to false to stop all AI calls (journal keeps working).
    ai_enabled: bool = field(default_factory=lambda: _bool("AI_ENABLED", True))

    # --- USDA FoodData Central -----------------------------------------
    usda_api_key: str = field(default_factory=lambda: os.getenv("USDA_API_KEY", "DEMO_KEY").strip())
    usda_base_url: str = field(
        default_factory=lambda: os.getenv("USDA_BASE_URL", "https://api.nal.usda.gov/fdc/v1").rstrip("/")
    )
    usda_timeout_seconds: int = field(default_factory=lambda: _int("USDA_TIMEOUT_SECONDS", 15))

    # --- Usage limits (cost control) -----------------------------------
    analysis_limit_per_visitor: int = field(default_factory=lambda: _int("ANALYSIS_LIMIT_PER_VISITOR", 5))
    analysis_limit_per_ip: int = field(default_factory=lambda: _int("ANALYSIS_LIMIT_PER_IP", 20))
    analysis_limit_global: int = field(default_factory=lambda: _int("ANALYSIS_LIMIT_GLOBAL", 100))
    # Optional code for the project team: skips the per-visitor and per-IP
    # limits (the global daily limit still applies). Leave empty to disable.
    demo_access_code: str = field(default_factory=lambda: os.getenv("DEMO_ACCESS_CODE", "").strip())
    requests_per_minute_per_ip: int = field(default_factory=lambda: _int("REQUESTS_PER_MINUTE_PER_IP", 120))
    max_upload_mb: int = field(default_factory=lambda: _int("MAX_UPLOAD_MB", 8))

    # --- Web -------------------------------------------------------------
    allowed_origins: list[str] = field(
        default_factory=lambda: _list("ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:8000")
    )
    # Optional regex, e.g. https://.*\.vercel\.app for Vercel preview deployments.
    allowed_origin_regex: str = field(default_factory=lambda: os.getenv("ALLOWED_ORIGIN_REGEX", "").strip())

    @property
    def uses_postgres(self) -> bool:
        return self.database_url.startswith(("postgres://", "postgresql://"))

    @property
    def ai_configured(self) -> bool:
        keys = {
            "gemini": self.gemini_api_key,
            "openai": self.openai_api_key,
            "anthropic": self.anthropic_api_key,
        }
        return bool(keys.get(self.ai_provider))


settings = Settings()
