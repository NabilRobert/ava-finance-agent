"""Migration 0093 goes down and up again: down, the rows holding the new tip `saving_tips` go
first so the old CHECK holds, and the other tips stay; up again, the new tip is kept."""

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
SHOWN = (
    "INSERT INTO chat_tips (user_id, shown_on, tip, shown_at) VALUES "
    "(:person, '2026-12-01', 'saving_tips', now()), (:person, '2026-12-02', 'web', now())"
)
SHOW_AGAIN = (
    "INSERT INTO chat_tips (user_id, shown_on, tip, shown_at) "
    "VALUES (:person, '2026-12-03', 'saving_tips', now())"
)
TIPS = "SELECT string_agg(tip, ',' ORDER BY shown_on) FROM chat_tips WHERE user_id = :person"


async def _run(database: str, statement: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            values = {"person": PERSON} if ":person" in statement else {}
            result = await connection.execute(text(statement), values)
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


def test_0093_goes_down_and_up_with_a_saving_tips_row(template_database: str) -> None:
    name = f"ava_0093_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    below = ScriptDirectory.from_config(config).get_revision("0093").down_revision
    assert isinstance(below, str)
    try:
        asyncio.run(_run(name, ADD_PERSON))
        asyncio.run(_run(name, SHOWN))
        command.downgrade(config, below)
        tips_below = asyncio.run(_run(name, TIPS))
        command.upgrade(config, "0093")
        asyncio.run(_run(name, SHOW_AGAIN))
        tips_after = asyncio.run(_run(name, TIPS))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert (tips_below, tips_after) == ("web", "web,saving_tips")
