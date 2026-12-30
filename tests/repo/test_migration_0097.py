"""Migration 0097 (D160): up, a reminder written before 0095 gets the day it was owed in the
person's zone, and the day joins the key, so one kind can be owed on several days; down, the
first of each kind and end stays, as the old key allows one. The free-month list and
`users.free_month_ends_on` come and go with it."""

import asyncio
import uuid
from collections.abc import Iterator
from datetime import date

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

PERSON = uuid.uuid4()
ADD_PERSON = (
    "INSERT INTO users (user_id, created_at, time_zone) VALUES (:person, now(), 'Asia/Jakarta')"
)
# 20:00 in UTC is 03:00 the next day in Jakarta.
ADD_OLD_REMINDER = (
    "INSERT INTO plan_reminders (user_id, kind, ends_on, owed_at) "
    "VALUES (:person, 'ends_soon', '2027-03-20', '2027-03-16 20:00+00')"
)
ADD_REMINDER_ON = (
    "INSERT INTO plan_reminders (user_id, kind, ends_on, owed_at, owed_on) "
    "VALUES (:person, 'ends_soon', '2027-03-20', now(), :day)"
)
OWED_ON = "SELECT string_agg(owed_on::text, ',' ORDER BY owed_on) FROM plan_reminders"
HAS_LIST = "SELECT to_regclass('free_month_fingerprints') IS NOT NULL"


async def _run(database: str, statement: str, values: dict[str, object]) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            result = await connection.execute(text(statement), values)
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


class _Database:
    """A throwaway copy of the template, migrated to 0096 with one person in it."""

    def __init__(self, template: str) -> None:
        self.name = f"ava_0097_{uuid.uuid4().hex[:8]}"
        create = f'CREATE DATABASE "{self.name}" TEMPLATE "{template}" OWNER ava_owner'
        asyncio.run(run_as_admin(create))
        self.config = Config(str(REPO_ROOT / "alembic.ini"))
        self.config.attributes["database_url"] = database_url("ava_owner", self.name)
        command.downgrade(self.config, "0096")
        self.run(ADD_PERSON)

    def run(self, statement: str, day: date | None = None) -> object:
        values: dict[str, object] = {"person": PERSON, "day": day}
        return asyncio.run(_run(self.name, statement, values))

    def drop(self) -> None:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{self.name}" WITH (FORCE)'))


@pytest.fixture
def migrating(template_database: str) -> Iterator[_Database]:
    made = _Database(template_database)
    yield made
    made.drop()


def test_an_old_reminder_gets_the_day_it_was_owed_in_the_persons_zone(
    migrating: _Database,
) -> None:
    migrating.run(ADD_OLD_REMINDER)
    command.upgrade(migrating.config, "0097")
    assert migrating.run(OWED_ON) == "2027-03-17"


def test_one_kind_can_then_be_owed_on_each_day(migrating: _Database) -> None:
    migrating.run(ADD_OLD_REMINDER)
    command.upgrade(migrating.config, "0097")
    migrating.run(ADD_REMINDER_ON, day=date(2027, 3, 18))
    assert migrating.run(OWED_ON) == "2027-03-17,2027-03-18"


def test_down_keeps_the_first_of_each_kind_and_end(migrating: _Database) -> None:
    command.upgrade(migrating.config, "0097")
    for day in (date(2027, 3, 18), date(2027, 3, 17), date(2027, 3, 19)):
        migrating.run(ADD_REMINDER_ON, day=day)
    command.downgrade(migrating.config, "0096")
    assert migrating.run(OWED_ON) == "2027-03-17"


def test_the_free_month_list_comes_and_goes(migrating: _Database) -> None:
    command.upgrade(migrating.config, "0097")
    assert migrating.run(HAS_LIST) is True
    command.downgrade(migrating.config, "0096")
    assert migrating.run(HAS_LIST) is False
