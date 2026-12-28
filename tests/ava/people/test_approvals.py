"""Newcomers from Telegram are let in at once (open sign-up, D78); the admin can Block one."""

import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import select

from ava.agreement import CURRENT_VERSION
from ava.content.tables import users
from ava.people.approvals import block_person

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, ava_client, headers
from ...support.scripted_model import scripted_model, services_with

# Each newcomer here has accepted the agreement (D35); test_agreement.py covers those who haven't.
PERSON = {
    "telegram_user_id": 424242,
    "display_name": "Test Person",
    "username": "test_person",
    "accepted_version": CURRENT_VERSION,
}


async def _register(client: httpx.AsyncClient, caller_key: str = CALLER_KEY) -> httpx.Response:
    return await client.post(
        "/v1/people/telegram", json=PERSON, headers={"X-Caller-Key": caller_key}
    )


async def _ask_status(databases: Databases, user_id: str) -> tuple[int, str | None]:
    services = services_with(scripted_model(None, lambda _results: "Hello."))
    async with ava_client(databases.app, services) as client:
        response = await client.post(
            "/v1/questions", json={"user_id": user_id, "question": "Hi?"}, headers=headers()
        )
    if not response.headers["content-type"].startswith("application/json"):
        return response.status_code, None  # a streamed answer: the gates let it through
    reason: str | None = response.json().get("reason")
    return response.status_code, reason


async def test_a_new_telegram_account_is_let_in_at_once(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        first = (await _register(client)).json()
        again = (await _register(client)).json()
    assert (first["status"], first["is_new"]) == ("approved", True)
    assert (again["user_id"], again["is_new"]) == (first["user_id"], False)


async def test_a_newcomer_may_ask_straight_away(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = (await _register(client)).json()["user_id"]
    assert await _ask_status(databases, user_id) == (200, None)


async def test_a_blocked_person_is_refused_as_unknown(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = (await _register(client)).json()["user_id"]
    async with databases.app.begin() as connection:
        assert await block_person(connection, uuid.UUID(user_id), datetime.now(UTC))
    assert await _ask_status(databases, user_id) == (404, "unknown_user")


async def test_blocking_forgets_the_name_and_ends_the_web_sessions(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = uuid.UUID((await _register(client)).json()["user_id"])
    now = datetime.now(UTC)
    async with databases.app.begin() as connection:
        await block_person(connection, user_id, now)
    async with databases.owner.connect() as connection:
        row = (
            await connection.execute(
                select(users.c.display_name, users.c.username, users.c.sessions_valid_after).where(
                    users.c.user_id == user_id
                )
            )
        ).one()
    assert (row.display_name, row.username, row.sessions_valid_after) == (None, None, now)


async def test_a_blocked_person_cannot_be_blocked_again(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = uuid.UUID((await _register(client)).json()["user_id"])
    async with databases.app.begin() as connection:
        assert await block_person(connection, user_id, datetime.now(UTC))
        assert not await block_person(connection, user_id, datetime.now(UTC))


async def test_a_blocked_person_messaging_again_gets_no_name_back(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = uuid.UUID((await _register(client)).json()["user_id"])
        async with databases.app.begin() as connection:
            await block_person(connection, user_id, datetime.now(UTC))
        again = (await _register(client)).json()
    async with databases.owner.connect() as connection:
        name = await connection.scalar(
            select(users.c.display_name).where(users.c.user_id == user_id)
        )
    assert (again["status"], name) == ("declined", None)


async def test_registering_needs_the_caller_key(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        response = await _register(client, caller_key="wrong")
    assert response.status_code == 401


async def test_a_telegram_user_starts_on_jakarta_time(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = (await _register(client)).json()["user_id"]
    async with databases.owner.connect() as connection:
        zone = await connection.scalar(
            select(users.c.time_zone).where(users.c.user_id == uuid.UUID(user_id))
        )
    assert zone == "Asia/Jakarta"


async def test_looking_a_person_up_registers_nobody(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        missing = await client.get("/v1/people/telegram/424242", headers=headers())
        user_id = (await _register(client)).json()["user_id"]
        found = await client.get("/v1/people/telegram/424242", headers=headers())
    assert missing.status_code == 404
    assert found.json() == {
        "user_id": user_id,
        "status": "approved",
        "display_name": "Test Person",
        "username": "test_person",
        "needs_agreement": False,
        "needs_setup": True,  # let in at once, so the first setup is owed (D43)
        "chosen_language": None,
        "is_frozen": False,
        "yosan_username": None,  # not set yet (D144)
        "needs_username": True,  # so the web asks for one before the app opens
    }
