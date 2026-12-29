"""Migration 0087 goes down and up again with the people kept: the table of
contact numbers goes and comes back, and Ava's login may add, change and delete rows."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

PERSON = uuid.uuid4()
ADD_PERSON = "INSERT INTO users (user_id, created_at) VALUES (:person, now())"
COUNT_PERSON = "SELECT count(*) FROM users WHERE user_id = :person"
HAS_TABLE = "SELECT to_regclass('contact_numbers') IS NOT NULL"
MAY_ADD = "SELECT has_table_privilege('ava_app', 'contact_numbers', 'INSERT')"
MAY_DELETE = "SELECT has_table_privilege('ava_app', 'contact_numbers', 'DELETE')"
MAY_CHANGE = "SELECT has_table_privilege('ava_app', 'contact_numbers', 'UPDATE')"
CHECKS = (HAS_TABLE, MAY_ADD, MAY_CHANGE, MAY_DELETE)


async def _run(database: str, statement: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            values = {"person": PERSON} if ":person" in statement else {}
            result = await connection.execute(text(statement), values)
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


def test_0087_goes_down_and_up_and_keeps_the_people(template_database: str) -> None:
    name = f"ava_0087_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    below = ScriptDirectory.from_config(config).get_revision("0087").down_revision
    assert isinstance(below, str)
    try:
        asyncio.run(_run(name, ADD_PERSON))
        command.downgrade(config, below)
        has_table_below = asyncio.run(_run(name, HAS_TABLE))
        command.upgrade(config, "0087")
        found = [
            asyncio.run(_run(name, check)) for check in (HAS_TABLE, MAY_ADD, MAY_CHANGE, MAY_DELETE)
        ]
        people = asyncio.run(_run(name, COUNT_PERSON))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert (has_table_below, found, people) == (False, [True, True, True, True], 1)
