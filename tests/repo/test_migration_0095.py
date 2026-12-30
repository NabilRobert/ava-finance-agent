"""Migration 0095 (D160): up, everyone already there becomes a test user and anyone added
later doesn't; down, the new reminder kinds' rows go first so the old CHECK holds, and the
older rows stay."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

THERE_BEFORE = uuid.uuid4()
JOINS_AFTER = uuid.uuid4()
ADD_PERSON = "INSERT INTO users (user_id, created_at) VALUES (:person, now())"
REMIND = (
    "INSERT INTO plan_reminders (user_id, kind, ends_on, owed_at) "
    "VALUES (:person, :kind, '2027-02-28', now())"
)
IS_TEST_USER = "SELECT is_test_user FROM users WHERE user_id = :person"
KINDS = "SELECT string_agg(kind, ',' ORDER BY kind) FROM plan_reminders WHERE user_id = :person"


async def _run(database: str, statement: str, values: dict[str, object]) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            result = await connection.execute(text(statement), values)
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


def _steps(name: str, config: Config, below: str) -> tuple[object, ...]:
    def run(statement: str, person: uuid.UUID, kind: str | None = None) -> object:
        values: dict[str, object] = {"person": person}
        if kind is not None:
            values["kind"] = kind
        return asyncio.run(_run(name, statement, values))

    command.downgrade(config, below)
    run(ADD_PERSON, THERE_BEFORE)
    run(REMIND, THERE_BEFORE, "ends_soon")
    command.upgrade(config, "0095")
    run(ADD_PERSON, JOINS_AFTER)
    run(REMIND, THERE_BEFORE, "last_extra_day")
    marks = (run(IS_TEST_USER, THERE_BEFORE), run(IS_TEST_USER, JOINS_AFTER))
    command.downgrade(config, below)
    kinds_below = run(KINDS, THERE_BEFORE)
    command.upgrade(config, "0095")
    return (*marks, kinds_below)


def test_0095_marks_everyone_there_as_test_users_and_goes_down_and_up(
    template_database: str,
) -> None:
    name = f"ava_0095_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    below = ScriptDirectory.from_config(config).get_revision("0095").down_revision
    assert isinstance(below, str)
    try:
        found = _steps(name, config, below)
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert found == (True, False, "ends_soon")
