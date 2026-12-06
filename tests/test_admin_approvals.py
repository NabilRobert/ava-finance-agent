"""Arthur's approval routes (D23): a second key, held only by the web back end."""

import uuid

import httpx

from ava.agreement import CURRENT_VERSION
from tests.ava_client import CALLER_KEY, add_person, admin_headers, ava_client
from tests.conftest import Databases

PERSON = {
    "telegram_user_id": 515151,
    "display_name": "Waiting Person",
    "username": "waiting",
    "accepted_version": CURRENT_VERSION,  # D35: accepted before registering
}


async def _waiting_person(client: httpx.AsyncClient) -> str:
    response = await client.post(
        "/v1/people/telegram", json=PERSON, headers={"X-Caller-Key": CALLER_KEY}
    )
    return str(response.json()["user_id"])


async def test_the_approval_routes_need_the_admin_key(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        without = await client.get("/v1/admin/approvals", headers=admin_headers(None))
        wrong = await client.get("/v1/admin/approvals", headers=admin_headers("wrong"))
        caller_only = await client.post(
            f"/v1/admin/approvals/members/{uuid.uuid4()}/{uuid.uuid4()}",
            json={"approve": True},
            headers={"X-Admin-Key": admin_headers()["X-Admin-Key"]},
        )
    assert (without.status_code, wrong.status_code, caller_only.status_code) == (401, 401, 401)


async def test_everything_waiting_is_listed_together(databases: Databases) -> None:
    owner_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        user_id = await _waiting_person(client)
        await client.post(
            "/v1/businesses",
            json={"user_id": str(owner_id), "name": "Toko"},
            headers={"X-Caller-Key": CALLER_KEY},
        )
        waiting = (await client.get("/v1/admin/approvals", headers=admin_headers())).json()
    assert [person["user_id"] for person in waiting["users"]] == [user_id]
    assert [business["name"] for business in waiting["businesses"]] == ["Toko"]
    assert waiting["members"] == []


async def test_approving_a_newcomer_lets_them_in_once(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _waiting_person(client)
        path = f"/v1/admin/approvals/users/{user_id}"
        first = await client.post(path, json={"approve": True}, headers=admin_headers())
        second = await client.post(path, json={"approve": True}, headers=admin_headers())
        waiting = (await client.get("/v1/admin/approvals", headers=admin_headers())).json()
    assert (first.status_code, second.status_code) == (200, 404)
    assert waiting["users"] == []
