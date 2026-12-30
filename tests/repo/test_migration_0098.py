"""Migration 0098 goes down and up again: the six tables of the unpaid deletion job (D160)
go and come back. Yosan's own login may write the days it told someone, but neither delete
them nor touch the job's notes and counts."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

COUNT_TABLES = (
    "SELECT count(*) FROM pg_tables WHERE tablename IN"
    " ('deletion_days_told', 'unpaid_notes', 'unpaid_deletion_counts',"
    " 'kept_start_day', 'unpaid_holds_ended', 'everyones_wait')"
)
MAY_TELL = "SELECT has_table_privilege('ava_app', 'deletion_days_told', 'SELECT, INSERT, UPDATE')"
MAY_FORGET = "SELECT has_table_privilege('ava_app', 'deletion_days_told', 'DELETE')"
MAY_NOTE = "SELECT has_table_privilege('ava_app', 'unpaid_notes', 'INSERT')"
MAY_COUNT = "SELECT has_table_privilege('ava_app', 'unpaid_deletion_counts', 'UPDATE')"
MAY_MOVE_THE_START = "SELECT has_table_privilege('ava_app', 'kept_start_day', 'UPDATE')"


async def _read(database: str, statement: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.connect() as connection:
            return await connection.scalar(text(statement))
    finally:
        await engine.dispose()


def test_0098_goes_down_and_up_with_only_the_rights_it_needs(template_database: str) -> None:
    name = f"ava_0098_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    below = ScriptDirectory.from_config(config).get_revision("0098").down_revision
    assert isinstance(below, str)
    try:
        command.downgrade(config, below)
        tables_below = asyncio.run(_read(name, COUNT_TABLES))
        command.upgrade(config, "0098")
        checks = (COUNT_TABLES, MAY_TELL, MAY_FORGET, MAY_NOTE, MAY_COUNT, MAY_MOVE_THE_START)
        found = [asyncio.run(_read(name, check)) for check in checks]
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert tables_below == 0
    assert found == [6, True, False, False, False, False]
