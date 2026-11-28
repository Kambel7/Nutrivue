"""Validated input models for the journal API."""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Category = Literal["breakfast", "lunch", "dinner", "snack"]

VISITOR_ID = re.compile(r"^[0-9a-fA-F-]{32,36}$")


def valid_day(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError("date must be YYYY-MM-DD") from exc


class MealItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    fdc_id: int | None = None
    grams: float = Field(gt=0, le=5000)
    source: Literal["ai", "manual"] = "manual"
    ai_grams: float | None = Field(default=None, ge=0, le=5000)

    @field_validator("name", mode="before")
    @classmethod
    def _strip(cls, value: object) -> str:
        return str(value or "").strip()


class MealIn(BaseModel):
    category: Category
    date: str
    time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    name: str = Field(min_length=1, max_length=120)
    image_id: str | None = Field(default=None, max_length=64)
    items: list[MealItemIn] = Field(min_length=1, max_length=30)

    @field_validator("date")
    @classmethod
    def _date(cls, value: str) -> str:
        return valid_day(value)

    @field_validator("name", mode="before")
    @classmethod
    def _strip(cls, value: object) -> str:
        return str(value or "").strip()


class GoalsIn(BaseModel):
    kcal: float = Field(ge=500, le=10000)
    protein: float = Field(ge=0, le=500)
    carbs: float = Field(ge=0, le=1500)
    fat: float = Field(ge=0, le=500)


DEFAULT_GOALS = {"kcal": 2000.0, "protein": 100.0, "carbs": 250.0, "fat": 70.0}
