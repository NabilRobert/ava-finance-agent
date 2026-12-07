"""Newcomers from Telegram wait for Arthur's approval; nothing works for them until then (D23)."""

import uuid

import httpx
from sqlalchemy import func, select

from ava.agreement import CURRENT_VERSION
from ava.approvals import decide, list_pending
from ava.content.tables import approval_requests, users
from tests.ava_client import CALLER_KEY, ava_client, headers
from tests.conftest import Databases
from tests.scripted_model import scripted_model, services_with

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


async def test_a_new_telegram_account_becomes_a_pending_user_once(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        first = (await _register(client)).json()
        again = (await _register(client)).json()
    assert (first["status"], first["is_new"]) == ("pending", True)
    assert (again["user_id"], again["is_new"]) == (first["user_id"], False)


async def test_a_pending_user_is_refused_until_approved(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = (await _register(client)).json()["user_id"]
    assert await _ask_status(databases, user_id) == (403, "awaiting_approval")
    async with databases.app.begin() as connection:
        assert await decide(connection, uuid.UUID(user_id), approve=True)
    assert await _ask_status(databases, user_id) == (200, None)


async def test_a_decision_forgets_the_newcomers_name(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = uuid.UUID((await _register(client)).json()["user_id"])
    async with databases.app.begin() as connection:
        assert [person.username for person in await list_pending(connection)] == ["test_person"]
        await decide(connection, user_id, approve=True)
        remaining = await connection.scalar(select(func.count()).select_from(approval_requests))
    assert remaining == 0


async def test_a_declined_user_is_refused_as_unknown(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = (await _register(client)).json()["user_id"]
    async with databases.app.begin() as connection:
        await decide(connection, uuid.UUID(user_id), approve=False)
    assert await _ask_status(databases, user_id) == (404, "unknown_user")


async def test_only_a_pending_user_can_be_decided(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = uuid.UUID((await _register(client)).json()["user_id"])
    async with databases.app.begin() as connection:
        assert await decide(connection, user_id, approve=True)
        assert not await decide(connection, user_id, approve=False)  # approved stays approved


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
        "status": "pending",
        "display_name": "Test Person",
        "username": "test_person",
        "needs_agreement": False,
        "needs_setup": False,  # only once approved (D43)
        "chosen_language": None,
    }
