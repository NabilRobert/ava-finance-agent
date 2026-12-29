"""POST /v1/plan-questions/counted (D147): the chats add one to how a plan message was
answered, a number per day, topic and outcome (ava/plans/plan_question_counts.py). No
person and no text is sent, so there is nothing to refuse for a person."""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ava.api.shared import state_of
from ava.parsing.plan_questions import PlanTopic
from ava.payments.admin_filters import admins_day
from ava.plans.plan_question_counts import CountedOutcome, count_plan_answer

router = APIRouter()


class PlanAnswerCountBody(BaseModel):
    topic: PlanTopic | Literal["menu", "unread"]
    outcome: CountedOutcome


class PlanAnswerCountResponse(BaseModel):
    status: Literal["counted"]


@router.post("/v1/plan-questions/counted")
async def plan_answer_counted(
    request: Request, body: PlanAnswerCountBody
) -> PlanAnswerCountResponse:
    async with state_of(request).engine.begin() as connection:
        await count_plan_answer(connection, admins_day(datetime.now(UTC)), body.topic, body.outcome)
    return PlanAnswerCountResponse(status="counted")
