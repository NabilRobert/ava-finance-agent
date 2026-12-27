"""Migration 0072 goes down while notices wait: a paused person and a sign-in nobody was told
of yet don't stop it, the people and the pause itself stay, and it goes up again empty."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

USER = uuid.uuid4()
WAITING_NOTICES = (
    "INSERT INTO users (user_id, created_at, frozen_at, frozen_reason, freeze_notice_due_at,"
    " signin_notice_due_at) VALUES (:user, now(), now(), 'asked', now(), now())"
)
KEPT = (
    "SELECT frozen_at IS NOT NULL AS is_frozen, freeze_notice_due_at, signin_notice_due_at"
    " FROM users WHERE user_id = :user"
)


async def _add_waiting_notices(database: str) -> None:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            await connection.execute(text(WAITING_NOTICES), {"user": USER})
    finally:
        await engine.dispose()


async def _kept(database: str) -> tuple[object, ...]:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.connect() as connection:
            return tuple((await connection.execute(text(KEPT), {"user": USER})).one())
    finally:
        await engine.dispose()


def test_0072_goes_down_with_notices_waiting_and_keeps_the_pause(template_database: str) -> None:
    name = f"ava_0072_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    try:
        asyncio.run(_add_waiting_notices(name))
        command.downgrade(config, "0071")
        command.upgrade(config, "head")
        kept = asyncio.run(_kept(name))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert kept == (True, None, None)
