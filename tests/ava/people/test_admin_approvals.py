"""The admin's routes (D23, D78, D79): a second key, held by the web back end and the bot."""

import uuid
from datetime import UTC, datetime

import httpx

from ava.agreement import CURRENT_VERSION
from ava.metadata.vocabulary import ApprovalStatus
from ava.people.businesses import create_business

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, add_person, admin_headers, ava_client

PERSON = {
    "telegram_user_id": 515151,
    "display_name": "New Person",
    "username": "newcomer",
    "accepted_version": CURRENT_VERSION,  # D35: accepted before registering
}


async def _newcomer(client: httpx.AsyncClient) -> str:
    response = await client.post(
        "/v1/people/telegram", json=PERSON, headers={"X-Caller-Key": CALLER_KEY}
    )
    return str(response.json()["user_id"])


async def test_the_admin_routes_need_the_admin_key(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        without = await client.get("/v1/admin/approvals", headers=admin_headers(None))
        wrong = await client.get("/v1/admin/approvals", headers=admin_headers("wrong"))
        caller_only = await client.post(
            f"/v1/admin/people/{uuid.uuid4()}/block",
            headers={"X-Admin-Key": admin_headers()["X-Admin-Key"]},
        )
    assert (without.status_code, wrong.status_code, caller_only.status_code) == (401, 401, 401)


async def test_only_a_business_from_before_d105_waits_for_the_admin(
    databases: Databases,
) -> None:
    owner_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        await create_business(
            connection, owner_id, "Toko", datetime.now(UTC), ApprovalStatus.PENDING
        )
    async with ava_client(databases.app) as client:
        await _newcomer(client)
        await client.post(
            "/v1/businesses",
            json={"user_id": str(owner_id), "name": "Warung"},
            headers=admin_headers(),
        )
        waiting = (await client.get("/v1/admin/approvals", headers=admin_headers())).json()
    assert [business["name"] for business in waiting["businesses"]] == ["Toko"]


async def test_blocking_works_once(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _newcomer(client)
        path = f"/v1/admin/people/{user_id}/block"
        first = await client.post(path, headers=admin_headers())
        second = await client.post(path, headers=admin_headers())
    assert (first.status_code, second.status_code) == (200, 404)


async def test_the_newcomer_count_covers_the_last_day(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        await _newcomer(client)
        counted = await client.get("/v1/admin/newcomers", headers=admin_headers())
    assert counted.json() == {"count": 1}
