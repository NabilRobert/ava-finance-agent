"""Migration 0077 (D127) gives asset drafts made before the release their full 7 days: on a
copy of the test database, a month-old draft outlives the next purge and goes a week later."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ava.deletion.retention import DRAFT_RETENTION, purge_expired

from ..conftest import REPO_ROOT, database_url, run_as_admin

SEED = (
    "INSERT INTO users (user_id, created_at, approval_status) VALUES (:user, now(), 'approved')",
    "INSERT INTO holding_drafts (draft_id, request_id, user_id, side, kind, name, unit, on_day,"
    " created_at) VALUES (gen_random_uuid(), gen_random_uuid(), :user, 'owned', 'savings',"
    " 'deposito', 'IDR', current_date, now() - interval '30 days')",
)


async def _seed(database: str) -> None:
    engine = create_async_engine(database_url("ava_owner", database))
    person = uuid.uuid4()
    try:
        async with engine.begin() as connection:
            for statement in SEED:
                await connection.execute(text(statement), {"user": person})
    finally:
        await engine.dispose()


async def _asset_drafts_purged(database: str, at: datetime) -> int:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        return (await purge_expired(engine, at)).holding_drafts
    finally:
        await engine.dispose()


def test_0077_gives_a_draft_from_before_it_seven_days_from_the_release(
    template_database: str,
) -> None:
    name = f"ava_0077_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    released_at = datetime.now(UTC)
    try:
        command.downgrade(config, "0075")
        asyncio.run(_seed(name))
        command.upgrade(config, "0077")
        assert asyncio.run(_asset_drafts_purged(name, released_at + timedelta(days=1))) == 0
        week_later = released_at + DRAFT_RETENTION + timedelta(hours=1)
        assert asyncio.run(_asset_drafts_purged(name, week_later)) == 1
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
