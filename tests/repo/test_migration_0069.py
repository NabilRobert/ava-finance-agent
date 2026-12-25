"""Migration 0069's backfill on a copy of the test database: a request from before it gets
the channel of the Ask exchange that names it (as its request, or as the save of its
draft), and a request no exchange names gets no channel, "not known"."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

USER = uuid.uuid4()
ASKED, SAVED, ALONE = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
DRAFTED = uuid.uuid4()  # the draft request whose save is SAVED
REQUEST = (
    "INSERT INTO requests (request_id, kind, status, started_at, schema_version, updated_at)"
    " VALUES (:request, 'ask', 'succeeded', now(), 1, now())"
)
EXCHANGE = (
    "INSERT INTO chat_messages (message_id, user_id, kind, channel, request_id,"
    " confirm_request_id, created_at) VALUES (gen_random_uuid(), :user, 'entry', :channel,"
    " :request, :confirm, now())"
)
SEED: tuple[tuple[str, dict[str, object]], ...] = (
    ("INSERT INTO users (user_id, created_at) VALUES (:user, now())", {}),
    (REQUEST, {"request": ASKED}),
    (REQUEST, {"request": SAVED}),
    (REQUEST, {"request": ALONE}),
    (EXCHANGE, {"channel": "whatsapp", "request": ASKED, "confirm": None}),
    (EXCHANGE, {"channel": "telegram", "request": DRAFTED, "confirm": SAVED}),
)
CHANNELS = (
    "SELECT requests.request_id, request_channels.channel FROM requests"
    " LEFT JOIN request_channels USING (request_id)"
)


async def _run(database: str, statements: tuple[tuple[str, dict[str, object]], ...]) -> None:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            for statement, values in statements:
                await connection.execute(text(statement), {"user": USER, **values})
    finally:
        await engine.dispose()


async def _channels(database: str) -> dict[uuid.UUID, str | None]:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.connect() as connection:
            rows = await connection.execute(text(CHANNELS))
            return {row.request_id: row.channel for row in rows}
    finally:
        await engine.dispose()


def test_0069_gives_old_requests_their_exchange_s_channel_and_leaves_the_rest_unknown(
    template_database: str,
) -> None:
    name = f"ava_0069_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    try:
        command.downgrade(config, "0068")
        asyncio.run(_run(name, SEED))
        command.upgrade(config, "head")
        channels = asyncio.run(_channels(name))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert channels == {ASKED: "whatsapp", SAVED: "telegram", ALONE: None}
