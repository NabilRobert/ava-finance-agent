"""A person's plan, for the Paket page (D129).

GET /v1/plan?user_id=   the plan today and until when, what is used and left, every plan,
                        and the plan reminder for the pop-up (api/plan_reminders.py)

While plans are off for the person (PLANS_START_ON unset, or after their today) the answer
is 404, as for the other plan routes: the page isn't shown then. Counts are the person's own,
across their businesses made since the start, as the limits count them.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.plan_reminders import PlanReminderJson
from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.plans.admission import next_month, question_counts, questions_back_on
from ava.plans.allowance import allowance_today
from ava.plans.catalog import (
    MONEY_BACK_WORKING_DAYS,
    PAYMENT_CHECK_WORKING_DAYS,
    PLANS,
    Plan,
    PlanName,
    QuestionWindow,
    questions_a_day_after,
)
from ava.plans.named_days import NamedDays, named_days
from ava.plans.plan_on import PaymentWaiting, PlanReason, PlanToday
from ava.plans.reminder_reads import owed_web_reminder
from ava.plans.unpaid_facts import unpaid_facts
from ava.plans.usage import month_start, receipts_used
from ava.request.gates import Admission

router = APIRouter()


class PlanLimitsJson(BaseModel):
    ai_questions: int  # per question_window
    question_window: QuestionWindow
    ai_questions_per_day: int
    # Once the month's are used, this many a day until the 1st (Pribadi's 3); 0 on Gratis.
    ai_questions_a_day_after: int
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


class WorkingDaysJson(BaseModel):
    fewest: int
    most: int


class PlanResponse(BaseModel):
    plan: PlanName
    reason: PlanReason  # paid, free_month, grace, unpaid, test_user (D160), or gratis until D160
    ends_on: date | None  # the last day of Pribadi; in grace, the day it ended; None on Gratis
    today: date  # the person's own day
    time_zone: str  # the zone that day is in (D43), which the plan's days and limits follow
    questions: UseJson  # over the plan's window: today on Gratis, this month on Pribadi
    # Today's: within the day's ceiling, or Pribadi's 3 a day once its 300 are used.
    questions_today: UseJson
    receipts: UseJson  # this month
    plans: list[PlanOfferJson]
    # The newest plan reminder not closed yet (D138), for the pop-up; None when none is.
    reminder: PlanReminderJson | None
    money_back_working_days: int  # v11's promise (D146), worded by the Paket page and chats
    payment_check_working_days: WorkingDaysJson  # how long a proof's check usually takes (v11)
    # D160: the first day frozen for not paying, if nothing more is paid; past while unpaid.
    # None for a test user.
    frozen_on: date | None = None
    # The deletion day a text may name (plans/named_days.py). None for a test user too, and
    # while no day can be named: a proof waits, say.
    deleted_on: date | None = None
    # Bug 276: "check", a proof the admin has yet to look at; "start", approved and its days
    # still to come. Either stops the freeze and the deletion. None: nothing waits.
    payment_waiting: PaymentWaiting | None = None
    is_free_month_used: bool = False  # D160: the free month was cut short, used before
    # D160: the free month's last day; paid days may follow it. None for a test user.
    free_month_ends_on: date | None = None
    is_test_user: bool = False  # never pays, reminded, frozen or deleted for not paying


def _offer(plan: Plan) -> PlanOfferJson:
    limits = PlanLimitsJson(
        ai_questions=plan.ai_questions,
        question_window=plan.question_window,
        ai_questions_per_day=plan.ai_questions_per_day,
        ai_questions_a_day_after=questions_a_day_after(plan),
        receipts_per_month=plan.receipts_per_month,
    )
    return PlanOfferJson(
        name=plan.name, price_minor=plan.price_minor, currency=plan.currency, limits=limits
    )


def _use(used: int, limit: int, back_on: date) -> UseJson:
    return UseJson(used=used, left=max(limit - used, 0), back_on=back_on)


@dataclass(frozen=True)
class PersonPlan:
    """Whose plan the answer is about, and the days its texts may name."""

    user_id: uuid.UUID
    today: PlanToday
    days: NamedDays | None  # None for a test user


async def _plan_response(
    connection: AsyncConnection, facts: PersonPlan, starts_on: date
) -> PlanResponse:
    user_id, today, days = facts.user_id, facts.today, facts.days
    plan = PLANS[today.plan]
    counts = await question_counts(connection, user_id, today, starts_on)
    allowed = allowance_today(plan, counts, today.today)
    receipts = await receipts_used(connection, user_id, month_start(today), starts_on)
    reminder = await owed_web_reminder(connection, user_id, datetime.now(UTC))
    return PlanResponse(
        plan=today.plan,
        reason=today.reason,
        ends_on=today.ends_on,
        today=today.today,
        time_zone=today.zone.key,
        questions=_use(counts.in_window, plan.ai_questions, questions_back_on(plan, today.today)),
        questions_today=UseJson(
            used=counts.today, left=allowed.left_today, back_on=allowed.back_on
        ),
        receipts=_use(receipts, plan.receipts_per_month, next_month(today.today)),
        plans=[_offer(each) for each in PLANS.values()],
        reminder=None if reminder is None else PlanReminderJson.of(reminder, days),
        money_back_working_days=MONEY_BACK_WORKING_DAYS,
        payment_check_working_days=WorkingDaysJson(
            fewest=PAYMENT_CHECK_WORKING_DAYS[0], most=PAYMENT_CHECK_WORKING_DAYS[-1]
        ),
        frozen_on=None if days is None else days.frozen_on,
        deleted_on=None if days is None else days.deleted_on,
        payment_waiting=today.payment_waiting,
        is_free_month_used=today.is_free_month_used,
        is_test_user=today.is_test_user,
        free_month_ends_on=today.free_month_ends_on,
    )


@router.get("/v1/plan", response_model=PlanResponse)
async def my_plan(
    request: Request, user_id: Annotated[uuid.UUID, Query()], caller_key: CallerKey = None
) -> PlanResponse | JSONResponse:
    state = state_of(request)
    starts_on = state.services.plans_start_on
    async with state.engine.connect() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "read",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        facts = await unpaid_facts(connection, user_id, datetime.now(UTC), starts_on)
        if facts.plan is None or starts_on is None:
            raise HTTPException(status_code=404, detail="plans have not started")
        theirs = PersonPlan(user_id, facts.plan, named_days(facts))
        return await _plan_response(connection, theirs, starts_on)
