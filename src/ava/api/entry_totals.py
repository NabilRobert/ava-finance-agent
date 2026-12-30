"""Ava's routes for Wawasan's range filters: money per day, month or year over any range,
and per category for that range (src/ava/entries/totals.py), and the range's highlights
(src/ava/entries/highlights.py).

GET /v1/entries/totals       periods, categories and the first entry's day
GET /v1/entries/highlights   counts, the biggest entries and money per weekday
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, model_validator

from ava.api.ledger_models import (
    CategoryTotalResponse,
    EntryCountResponse,
    EntryResponse,
    HighlightsResponse,
    PeriodTotalResponse,
    TotalsResponse,
    WeekdayTotalResponse,
)
from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.entries.highlights import biggest_entries, entry_counts, weekday_totals
from ava.entries.totals import DayRange, Grain, category_totals, first_entry_day, period_totals
from ava.request.gates import Admission
from ava.request.owners import owner_of

# One bar per day stops at a year: more would be thinner than a pixel on a phone.
MAX_DAYS_BY_DAY = 366

router = APIRouter()


class RangeFilter(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    date_from: date
    date_to: date

    @model_validator(mode="after")
    def _in_order(self) -> "RangeFilter":
        if self.date_to < self.date_from:
            raise ValueError("date_to is before date_from: swap them")
        return self

    @property
    def days(self) -> DayRange:
        return DayRange(self.date_from, self.date_to)

    def admission(self, caller_key: str | None) -> Admission:
        return Admission(caller_key, None, self.user_id, self.business_id)


class TotalsFilter(RangeFilter):
    grain: Grain = Grain.MONTH

    @model_validator(mode="after")
    def _fits(self) -> "TotalsFilter":
        span = (self.date_to - self.date_from).days
        if self.grain == Grain.DAY and span >= MAX_DAYS_BY_DAY:
            raise ValueError(
                f"one bar per day covers at most {MAX_DAYS_BY_DAY} days: pick month or year"
            )
        return self


@router.get("/v1/entries/totals", response_model=TotalsResponse)
async def totals_for_range(
    request: Request, totals_filter: Annotated[TotalsFilter, Query()], caller_key: CallerKey = None
) -> TotalsResponse | JSONResponse:
    days = totals_filter.days
    admission = totals_filter.admission(caller_key)
    async with state_of(request).engine.connect() as connection:
        refusal = await refusal_of(connection, admission, "read", starts_on=plans_start_of(request))
        if refusal is not None:
            return refusal
        owner = owner_of(admission)
        first_day = await first_entry_day(connection, owner)
        periods = await period_totals(connection, owner, days, totals_filter.grain)
        categories = await category_totals(connection, owner, days)
    return TotalsResponse(
        grain=totals_filter.grain,
        periods=[PeriodTotalResponse.model_validate(period) for period in periods],
        categories=[CategoryTotalResponse.model_validate(total) for total in categories],
        first_day=first_day,
    )


@router.get("/v1/entries/highlights", response_model=HighlightsResponse)
async def highlights_for_range(
    request: Request, range_filter: Annotated[RangeFilter, Query()], caller_key: CallerKey = None
) -> HighlightsResponse | JSONResponse:
    days = range_filter.days
    admission = range_filter.admission(caller_key)
    async with state_of(request).engine.connect() as connection:
        refusal = await refusal_of(connection, admission, "read", starts_on=plans_start_of(request))
        if refusal is not None:
            return refusal
        owner = owner_of(admission)
        counts = await entry_counts(connection, owner, days)
        biggest = await biggest_entries(connection, owner, days)
        weekdays = await weekday_totals(connection, owner, days)
    return HighlightsResponse(
        counts=[EntryCountResponse.model_validate(count) for count in counts],
        biggest=[EntryResponse.model_validate(entry) for entry in biggest],
        weekdays=[WeekdayTotalResponse.model_validate(total) for total in weekdays],
    )
