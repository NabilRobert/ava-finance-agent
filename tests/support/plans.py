"""Helpers for plan tests (D129): a person who joined on a day, in a zone, and their paid
periods. Synthetic data only."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import update

from ava.content.plan_tables import paid_periods
from ava.content.tables import users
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
