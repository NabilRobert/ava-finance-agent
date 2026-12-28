"""A person's plan, for the Paket page (D129).

GET /v1/plan?user_id=   the plan today and until when, what is used and left, every plan

While plans are off for the person (PLANS_START_ON unset, or after their today) the answer
is 404, as for the other plan routes: the page isn't shown then. Counts are the person's own,
across their businesses made since the start, as the limits count them.
"""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.shared import CallerKey, refusal_of, state_of
from ava.plans.admission import next_month, questions_back_on
from ava.plans.catalog import PLANS, Plan, PlanName, QuestionWindow
from ava.plans.plan_on import PlanReason, PlanToday, plan_on
from ava.plans.usage import ai_questions_used, month_start, receipts_used, window_start
from ava.request.gates import Admission

router = APIRouter()


class PlanLimitsJson(BaseModel):
    ai_questions: int  # per question_window
    question_window: QuestionWindow
    ai_questions_per_day: int
    receipts_per_month: int


class PlanOfferJson(BaseModel):
    """One plan, for the page's side-by-side."""

    name: PlanName
    price_minor: int  # a month, whole rupiah
    currency: str
    limits: PlanLimitsJson


class UseJson(BaseModel):
    used: int
    left: int
    back_on: date  # when the count starts again, in the person's own zone


class PlanResponse(BaseModel):
    plan: PlanName
    reason: PlanReason  # paid, free_month, grace or gratis
    ends_on: date | None  # the last day of Pribadi (or of its grace); None on Gratis
    today: date  # the person's own day
    questions: UseJson  # over the plan's window: today on Gratis, this month on Pribadi
    questions_today: UseJson  # within the daily ceiling
    receipts: UseJson  # this month
    plans: list[PlanOfferJson]


def _offer(plan: Plan) -> PlanOfferJson:
    limits = PlanLimitsJson(
        ai_questions=plan.ai_questions,
        question_window=plan.question_window,
        ai_questions_per_day=plan.ai_questions_per_day,
        receipts_per_month=plan.receipts_per_month,
    )
    return PlanOfferJson(
        name=plan.name, price_minor=plan.price_minor, currency=plan.currency, limits=limits
    )


def _use(used: int, limit: int, back_on: date) -> UseJson:
    return UseJson(used=used, left=max(limit - used, 0), back_on=back_on)


async def _plan_response(
    connection: AsyncConnection, user_id: uuid.UUID, today: PlanToday, starts_on: date
) -> PlanResponse:
    plan = PLANS[today.plan]
    in_window = await ai_questions_used(connection, user_id, window_start(plan, today), starts_on)
    midnight = datetime.combine(today.today, time(0), today.zone)
    on_this_day = await ai_questions_used(connection, user_id, midnight, starts_on)
    receipts = await receipts_used(connection, user_id, month_start(today), starts_on)
    tomorrow = today.today + timedelta(days=1)
    return PlanResponse(
        plan=today.plan,
        reason=today.reason,
        ends_on=today.ends_on,
        today=today.today,
        questions=_use(in_window, plan.ai_questions, questions_back_on(plan, today.today)),
        questions_today=_use(on_this_day, plan.ai_questions_per_day, tomorrow),
        receipts=_use(receipts, plan.receipts_per_month, next_month(today.today)),
        plans=[_offer(each) for each in PLANS.values()],
    )


@router.get("/v1/plan", response_model=PlanResponse)
async def my_plan(
    request: Request, user_id: Annotated[uuid.UUID, Query()], caller_key: CallerKey = None
) -> PlanResponse | JSONResponse:
    state = state_of(request)
    starts_on = state.services.plans_start_on
    async with state.engine.connect() as connection:
        refusal = await refusal_of(connection, Admission(caller_key, None, user_id, None), "read")
        if refusal is not None:
            return refusal
        today = await plan_on(connection, user_id, datetime.now(UTC), starts_on)
        if today is None or starts_on is None:
            raise HTTPException(status_code=404, detail="plans have not started")
        return await _plan_response(connection, user_id, today, starts_on)
