"""Helpers for plan tests (D129): a person who joined on a day, in a zone, and their paid
periods. Synthetic data only."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import Insert, update

from ava.content.payment_tables import payment_requests
from ava.content.plan_tables import model_questions, paid_periods
from ava.content.tables import businesses, memberships, users
from ava.metadata.tables import requests, steps
from ava.payments.vocabulary import RequestState
from ava.plans.catalog import PlanName

from ..conftest import Databases
from .ava_client import add_person

JAKARTA = "Asia/Jakarta"


async def person_who_joined(
    databases: Databases, joined: datetime, zone: str = JAKARTA
) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(created_at=joined, time_zone=zone)
        )
    return user_id


async def move_join_day(databases: Databases, user_id: uuid.UUID, joined: datetime) -> None:
    """As if they had joined then: before D160's free month, say, to be past it."""
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(created_at=joined)
        )


async def add_paid_period(
    databases: Databases, user_id: uuid.UUID, first_day: date, last_day: date
) -> None:
    async with databases.app.begin() as connection:
        await connection.execute(
            paid_periods.insert().values(
                period_id=uuid.uuid4(),
                user_id=user_id,
                plan=PlanName.PRIBADI,
                first_day=first_day,
                last_day=last_day,
                created_at=datetime.now(UTC),
            )
        )


async def asked_a_model(
    databases: Databases,
    user_id: uuid.UUID,
    at: datetime,
    status: str = "succeeded",
    business_id: uuid.UUID | None = None,
) -> None:
    """One question that got a place in the model's line, ending with `status`."""
    request_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(_request(request_id, user_id, "ask", status, at, business_id))
        await connection.execute(
            model_questions.insert().values(
                request_id=request_id, user_id=user_id, business_id=business_id, asked_at=at
            )
        )


async def stored_receipt(
    databases: Databases, user_id: uuid.UUID, at: datetime, business_id: uuid.UUID | None = None
) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            _request(uuid.uuid4(), user_id, "attach", "succeeded", at, business_id)
        )


def _request(
    request_id: uuid.UUID,
    user_id: uuid.UUID,
    kind: str,
    status: str,
    at: datetime,
    business_id: uuid.UUID | None,
) -> Insert:
    refusal = "daily_limit" if status == "refused" else None
    return requests.insert().values(
        request_id=request_id, user_id=user_id, business_id=business_id, kind=kind,
        status=status, refusal_reason=refusal, started_at=at, schema_version=1, updated_at=at,
        document_type="receipt" if kind == "attach" else None,
    )  # fmt: skip


async def business_made(databases: Databases, user_id: uuid.UUID, made: datetime) -> uuid.UUID:
    business_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            businesses.insert().values(business_id=business_id, created_at=made)
        )
        await connection.execute(
            memberships.insert().values(user_id=user_id, business_id=business_id, role="owner")
        )
    return business_id


async def spent_on_a_question(
    databases: Databases, user_id: uuid.UUID, at: datetime, microusd: int
) -> None:
    """One answered question of theirs whose model call cost `microusd`."""
    request_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(_request(request_id, user_id, "ask", "succeeded", at, None))
        await connection.execute(
            steps.insert().values(
                step_id=uuid.uuid4(), request_id=request_id, attempt=1, step_kind="generate",
                status="succeeded", latency_ms=1, input_tokens=1, output_tokens=1,
                estimated_cost_microusd=microusd, started_at=at, schema_version=1, updated_at=at,
            )
        )  # fmt: skip


async def ask_for_a_renewal(
    databases: Databases, user_id: uuid.UUID, state: RequestState, at: datetime
) -> None:
    """A Pribadi request for one month, already in `state`."""
    async with databases.owner.begin() as connection:
        await connection.execute(
            payment_requests.insert().values(
                request_id=uuid.uuid4(),
                user_id=user_id,
                plan=PlanName.PRIBADI,
                months=1,
                amount_minor=40_000,
                currency="IDR",
                state=state,
                created_at=at,
            )
        )
