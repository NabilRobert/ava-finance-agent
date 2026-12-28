"""Migration 0080 goes down and up again: the reminder table and the approved email's column
go and come back, with Ava's login able to stamp a reminder told, and a reminder going with
its person."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

PERSON = uuid.uuid4()
# What 0080 adds: the table and the column, counted together.
HAS_TABLES = (
    "SELECT (SELECT count(*) FROM pg_tables WHERE tablename = 'plan_reminders')"
    " + (SELECT count(*) FROM information_schema.columns"
    " WHERE table_name = 'payment_requests' AND column_name = 'approved_emailed_at')"
)
MAY_STAMP = "SELECT has_table_privilege('ava_app', 'plan_reminders', 'UPDATE')"
ADD_PERSON = "INSERT INTO users (user_id, created_at) VALUES (:person, now())"
ADD_REMINDER = (
    "INSERT INTO plan_reminders (user_id, kind, ends_on, owed_at)"
    " VALUES (:person, 'last_day', '2027-03-31', now())"
)
REMOVE_PERSON = "DELETE FROM users WHERE user_id = :person"
COUNT_REMINDERS = "SELECT count(*) FROM plan_reminders"


async def _run(database: str, statement: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            values = {"person": PERSON} if ":person" in statement else {}
            result = await connection.execute(text(statement), values)
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


def test_0080_goes_down_and_up_and_its_reminders_go_with_the_person(
    template_database: str,
) -> None:
    name = f"ava_0080_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    try:
        command.downgrade(config, "0081")
        tables_down = asyncio.run(_run(name, HAS_TABLES))
        command.upgrade(config, "0080")
        tables_up = asyncio.run(_run(name, HAS_TABLES))
        may_stamp = asyncio.run(_run(name, MAY_STAMP))
        for statement in (ADD_PERSON, ADD_REMINDER, REMOVE_PERSON):
            asyncio.run(_run(name, statement))
        left = asyncio.run(_run(name, COUNT_REMINDERS))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert (tables_down, tables_up, may_stamp, left) == (0, 2, True, 0)
