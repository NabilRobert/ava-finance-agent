"""Migration 0099 (D161): Ava's own login may take an entry off the free-month list, never
write or change one, and going down takes that back."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

GRANTS = (
    "SELECT string_agg(privilege, ',') FROM unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE'])"
    " AS privilege WHERE has_table_privilege('ava_app', 'free_month_fingerprints', privilege)"
)


async def _grants(database: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.connect() as connection:
            return await connection.scalar(text(GRANTS))
    finally:
        await engine.dispose()


def test_ava_may_only_read_and_remove_free_month_entries(template_database: str) -> None:
    name = f"ava_0099_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    below = ScriptDirectory.from_config(config).get_revision("0099").down_revision
    assert isinstance(below, str)
    try:
        now = asyncio.run(_grants(name))
        command.downgrade(config, below)
        kept_below = asyncio.run(_grants(name))
        command.upgrade(config, "0099")
        again = asyncio.run(_grants(name))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert (now, kept_below, again) == ("SELECT,DELETE", "SELECT", "SELECT,DELETE")
