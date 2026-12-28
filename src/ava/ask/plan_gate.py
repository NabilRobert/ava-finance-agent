"""Ask's side of the plans (D129): which daily rule a question meets, and the plan's
check just before a model answers.

Before plans start, and in a business made before they started, a question meets the old
rule: 30 a day, every question counted, fixed lines too. Once plans apply, only a question
a model answers counts: fixed lines, plain answers (D125) and cached answers are free and
never stop. The model's question is counted against the plan (3 a day on Gratis, 300 a
month on Pribadi), Pribadi keeps the old 30-a-day ceiling on model answers, and Gratis
people together stay within half of today's budget slice.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.limits.rate_limits import PersonLimits, local_midnight
from ava.metadata.vocabulary import RefusalReason
from ava.plans.admission import admit_ai_question, is_older_business
from ava.plans.catalog import PlanName
from ava.plans.gratis_share import ensure_gratis_share
from ava.plans.plan_on import plan_on, plans_are_on
from ava.plans.usage import ai_questions_used, note_model_question
from ava.request.gates import RefusedError


@dataclass(frozen=True)
class PlanAsk:
    """One question, as the plans see it."""

    request_id: uuid.UUID
    user_id: uuid.UUID
    business_id: uuid.UUID | None
    today: date  # the asker's own day
    starts_on: date | None  # when plans start; None: never set


async def plans_apply(connection: AsyncConnection, ask: PlanAsk) -> bool:
    """Whether this question meets the plans' rule rather than the old daily 30. Costs no
    query until plans have started, and one only for a question asked in a business."""
    if ask.starts_on is None or not plans_are_on(ask.starts_on, ask.today):
        return False
    return not await is_older_business(connection, ask.business_id, ask.starts_on)


async def admit_model_answer(
    connection: AsyncConnection, ask: PlanAsk, limits: PersonLimits, budget_usd: float
) -> None:
    """Refuses, or counts, a question a model is about to answer. Runs in the request's
    transaction under the person's lock, so two questions at once can't both take the
    last one; the count it writes is undone if the request is refused later."""
    assert ask.starts_on is not None  # plans_apply said yes
    now = datetime.now(UTC)
    plan = await plan_on(connection, ask.user_id, now, ask.starts_on)
    if plan is None:
        return  # their day turned back before the start: their zone moved (D43)
    await admit_ai_question(connection, ask.user_id, plan, ask.starts_on)
    if plan.plan == PlanName.PRIBADI:
        await _admit_daily_ceiling(connection, ask, limits, now)
    else:
        await ensure_gratis_share(connection, budget_usd, now, ask.starts_on)
    await note_model_question(connection, ask.request_id, ask.user_id, ask.business_id, now)


async def _admit_daily_ceiling(
    connection: AsyncConnection, ask: PlanAsk, limits: PersonLimits, now: datetime
) -> None:
    """Pribadi keeps the old 30 a day, now counting only model answers."""
    assert ask.starts_on is not None
    since = await local_midnight(connection, ask.user_id, now)
    answered_today = await ai_questions_used(connection, ask.user_id, since, ask.starts_on)
    if answered_today >= limits.questions_per_day:
        raise RefusedError(RefusalReason.DAILY_LIMIT)
