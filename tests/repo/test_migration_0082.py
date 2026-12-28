"""Migration 0082 on a database that already has people: a person with an entry, a plan and
a payment keeps them all, starts with no username, and the downgrade takes only what 0082
added; Ava's login can record a username change."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

PERSON = uuid.uuid4()
# What 0082 adds: two columns on users and the change table, counted together.
HAS_ITS_PARTS = (
    "SELECT (SELECT count(*) FROM information_schema.columns WHERE table_name = 'users'"
    " AND column_name IN ('yosan_username', 'username_asked_at'))"
    " + (SELECT count(*) FROM pg_tables WHERE tablename = 'username_changes')"
)
ADD_PERSON = (
    "INSERT INTO users (user_id, created_at, display_name, username)"
    " VALUES (:person, now(), 'Citra', 'citra_tg')"
)
ADD_ENTRY = (
    "INSERT INTO ledger_entries (entry_id, user_id, transaction_name, amount_minor, currency,"
    " occurred_on) VALUES (gen_random_uuid(), :person, 'kopi', 25000, 'IDR', '2027-01-02')"
)
ADD_PERIOD = (
    "INSERT INTO paid_periods (period_id, user_id, plan, first_day, last_day, created_at)"
    " VALUES (gen_random_uuid(), :person, 'pribadi', '2027-01-01', '2027-01-31', now())"
)
ADD_PAYMENT = (
    "INSERT INTO payment_requests (request_id, user_id, plan, months, amount_minor, currency,"
    " state, created_at) VALUES (gen_random_uuid(), :person, 'pribadi', 1, 40000, 'IDR',"
    " 'active', now())"
)
# The person's own rows, and their username: 1 + 1 + 1 rows, and NULL.
THEIRS = (
    "SELECT (SELECT count(*) FROM ledger_entries WHERE user_id = :person)"
    " + (SELECT count(*) FROM paid_periods WHERE user_id = :person)"
    " + (SELECT count(*) FROM payment_requests WHERE user_id = :person)"
)
THEIR_USERNAME = "SELECT yosan_username IS NULL FROM users WHERE user_id = :person"
MAY_RECORD_A_CHANGE = "SELECT has_table_privilege('ava_app', 'username_changes', 'INSERT')"


async def _run(database: str, statement: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            values = {"person": PERSON} if ":person" in statement else {}
            result = await connection.execute(text(statement), values)
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


def test_0082_keeps_existing_people_and_their_data_and_goes_down_again(
    template_database: str,
) -> None:
    name = f"ava_0082_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    try:
        command.downgrade(config, "0080")
        for statement in (ADD_PERSON, ADD_ENTRY, ADD_PERIOD, ADD_PAYMENT):
            asyncio.run(_run(name, statement))
        parts_before = asyncio.run(_run(name, HAS_ITS_PARTS))
        command.upgrade(config, "0082")
        parts_up = asyncio.run(_run(name, HAS_ITS_PARTS))
        theirs_up = asyncio.run(_run(name, THEIRS))
        no_username = asyncio.run(_run(name, THEIR_USERNAME))
        may_record = asyncio.run(_run(name, MAY_RECORD_A_CHANGE))
        command.downgrade(config, "0080")
        parts_down = asyncio.run(_run(name, HAS_ITS_PARTS))
        theirs_down = asyncio.run(_run(name, THEIRS))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert (parts_before, parts_up, parts_down) == (0, 3, 0)
    assert (theirs_up, theirs_down, no_username, may_record) == (3, 3, True, True)
