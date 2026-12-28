"""Migration 0079 goes down and up again with a paid period kept, and takes back what it
let Ava's login do to paid periods."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

PERSON = uuid.uuid4()
ADD_PERSON = "INSERT INTO users (user_id, created_at) VALUES (:person, now())"
ADD_PERIOD = (
    "INSERT INTO paid_periods (period_id, user_id, plan, first_day, last_day, created_at)"
    " VALUES (:person, :person, 'pribadi', '2027-03-01', '2027-03-31', now())"
)
COUNT_PERIODS = "SELECT count(*) FROM paid_periods WHERE user_id = :person"
MAY_DELETE = "SELECT has_table_privilege('ava_app', 'paid_periods', 'DELETE')"


async def _run(database: str, statement: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            values = {"person": PERSON} if ":person" in statement else {}
            result = await connection.execute(text(statement), values)
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


def test_0079_goes_down_and_up_with_a_paid_period_kept(template_database: str) -> None:
    name = f"ava_0079_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    try:
        asyncio.run(_run(name, ADD_PERSON))
        asyncio.run(_run(name, ADD_PERIOD))
        command.downgrade(config, "0078")
        may_delete = asyncio.run(_run(name, MAY_DELETE))
        command.upgrade(config, "0079")
        periods = asyncio.run(_run(name, COUNT_PERIODS))
        may_delete_again = asyncio.run(_run(name, MAY_DELETE))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert (may_delete, periods, may_delete_again) == (False, 1, True)
