"""Ava's route for Wawasan's range filters: money per day, month or year over any range,
and per category for that range (src/ava/entry_totals.py).

GET /v1/entries/totals   periods, categories and the first entry's day
"""

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, model_validator

from ava.api_shared import CallerKey, refusal_of, state_of
from ava.entry_totals import DayRange, Grain, category_totals, first_entry_day, period_totals
from ava.gates import Admission
from ava.owners import owner_of

# One bar per day stops at a year: more would be thinner than a pixel on a phone.
MAX_DAYS_BY_DAY = 366

router = APIRouter()


class TotalsFilter(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    date_from: date
    date_to: date
    grain: Grain = Grain.MONTH

    @model_validator(mode="after")
    def _fits(self) -> "TotalsFilter":
        if self.date_to < self.date_from:
            raise ValueError("date_to is before date_from: swap them")
        span = (self.date_to - self.date_from).days
        if self.grain == Grain.DAY and span >= MAX_DAYS_BY_DAY:
            raise ValueError(
                f"one bar per day covers at most {MAX_DAYS_BY_DAY} days: pick month or year"
            )
        return self


@router.get("/v1/entries/totals", response_model=None)
async def totals_for_range(
    request: Request, totals_filter: Annotated[TotalsFilter, Query()], caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    days = DayRange(totals_filter.date_from, totals_filter.date_to)
    admission = Admission(caller_key, None, totals_filter.user_id, totals_filter.business_id)
    async with state_of(request).engine.connect() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is not None:
            return refusal
        owner = owner_of(admission)
        first_day = await first_entry_day(connection, owner)
        return {
            "grain": totals_filter.grain.value,
            "periods": await period_totals(connection, owner, days, totals_filter.grain),
            "categories": await category_totals(connection, owner, days),
            "first_day": first_day.isoformat() if first_day else None,
        }
