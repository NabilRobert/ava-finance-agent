"""Businesses (D23, D79, D105): made by the admin, joined by invite link.

The admin's business works at once. One made before D105 still waits for the admin's
approval, and nothing in it works until then. A member who opened an invite link waits
for its owner. Ava keeps only each link token's hash.
"""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select, update

from ava.content.tables import business_invites, join_requests, users
from ava.metadata.vocabulary import ApprovalStatus
from ava.people.businesses import create_business

from ...conftest import Databases
from ...support.ava_client import add_person, admin_headers, ava_client, headers

CALLER = {"X-Caller-Key": headers()["X-Caller-Key"]}


async def _new_business(client: httpx.AsyncClient, owner_id: uuid.UUID) -> str:
    body = {"user_id": str(owner_id), "name": "Warung Test"}
    response = await client.post("/v1/businesses", json=body, headers=admin_headers())
    assert response.status_code == 200
    return str(response.json()["business_id"])


async def _business_from_before_d105(databases: Databases, owner_id: uuid.UUID) -> str:
    """A business still waiting for the admin, as anyone could make one before D105."""
    async with databases.app.begin() as connection:
        made = await create_business(
            connection, owner_id, "Warung Test", datetime.now(UTC), ApprovalStatus.PENDING
        )
    return str(made)


async def _approve(client: httpx.AsyncClient, path: str) -> None:
    response = await client.post(
        f"/v1/admin/approvals/{path}", json={"approve": True}, headers=admin_headers()
    )
    assert response.status_code == 200


async def _decide_joiner(
    client: httpx.AsyncClient,
    owner_id: uuid.UUID,
    business_id: str,
    member_id: uuid.UUID,
    approve: bool = True,
) -> httpx.Response:
    body = {"user_id": str(owner_id), "approve": approve}
    path = f"/v1/businesses/{business_id}/members/{member_id}"
    return await client.post(path, json=body, headers=CALLER)


async def _invite(
    client: httpx.AsyncClient, user_id: uuid.UUID, business_id: str
) -> httpx.Response:
    return await client.post(
        f"/v1/businesses/{business_id}/invites", json={"user_id": str(user_id)}, headers=CALLER
    )


async def _join(client: httpx.AsyncClient, user_id: uuid.UUID, token: str) -> httpx.Response:
    body = {"user_id": str(user_id), "token": token, "display_name": "Joiner", "username": "j"}
    return await client.post("/v1/businesses/join", json=body, headers=CALLER)


async def _draft_status(
    client: httpx.AsyncClient, user_id: uuid.UUID, business_id: str
) -> tuple[int, str | None]:
    body = {"user_id": str(user_id), "business_id": business_id, "text": "gula 20rb"}
    response = await client.post("/v1/entries/drafts", json=body, headers=headers())
    return response.status_code, response.json().get("reason")


async def test_the_admins_new_business_works_at_once(databases: Databases) -> None:
    owner_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        business_id = await _new_business(client, owner_id)
        assert (await _draft_status(client, owner_id, business_id))[0] == 200


async def test_making_a_business_needs_the_admin_key(databases: Databases) -> None:
    owner_id = await add_person(databases.app)
    body = {"user_id": str(owner_id), "name": "Warung Test"}
    async with ava_client(databases.app) as client:
        made = await client.post("/v1/businesses", json=body, headers=CALLER)
        listed = await client.get(
            "/v1/businesses", params={"user_id": str(owner_id)}, headers=CALLER
        )
    assert made.status_code == 401
    assert listed.json()["businesses"] == []


async def test_a_business_from_before_d105_waits_for_the_admin(databases: Databases) -> None:
    owner_id = await add_person(databases.app)
    business_id = await _business_from_before_d105(databases, owner_id)
    async with ava_client(databases.app) as client:
        assert await _draft_status(client, owner_id, business_id) == (403, "not_a_member")
        await _approve(client, f"businesses/{business_id}")
        assert (await _draft_status(client, owner_id, business_id))[0] == 200


async def test_only_the_owner_of_an_approved_business_can_invite(databases: Databases) -> None:
    owner_id, stranger_id = await add_person(databases.app), await add_person(databases.app)
    business_id = await _business_from_before_d105(databases, owner_id)
    async with ava_client(databases.app) as client:
        assert (await _invite(client, owner_id, business_id)).status_code == 403  # pending
        await _approve(client, f"businesses/{business_id}")
        assert (await _invite(client, stranger_id, business_id)).status_code == 403
        token = (await _invite(client, owner_id, business_id)).json()["token"]
        await _join(client, stranger_id, token)
        await _decide_joiner(client, owner_id, business_id, stranger_id)
        assert (await _invite(client, stranger_id, business_id)).status_code == 403  # a member


async def test_a_joining_member_waits_for_the_owner(databases: Databases) -> None:
    owner_id, joiner_id = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        business_id = await _new_business(client, owner_id)
        token = (await _invite(client, owner_id, business_id)).json()["token"]
        joined = (await _join(client, joiner_id, token)).json()
        assert (joined["status"], joined["is_new"]) == ("requested", True)
        assert await _draft_status(client, joiner_id, business_id) == (403, "not_a_member")
        assert (await _decide_joiner(client, owner_id, business_id, joiner_id)).status_code == 200
        assert (await _draft_status(client, joiner_id, business_id))[0] == 200


@pytest.mark.usefixtures("japanese_on")  # the saved Japanese is passed on (D154)
async def test_a_join_request_says_where_to_tell_the_owner(databases: Databases) -> None:
    owner_id, joiner_id = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        business_id = await _new_business(client, owner_id)
        token = (await _invite(client, owner_id, business_id)).json()["token"]
        async with databases.owner.begin() as connection:
            await connection.execute(
                update(users)
                .where(users.c.user_id == owner_id)
                .values(telegram_user_id=777001, language="ja")
            )
        joined = (await _join(client, joiner_id, token)).json()
    assert joined == {
        "status": "requested",
        "is_new": True,
        "business_id": business_id,
        "business_name": "Warung Test",
        "owner_telegram_id": 777001,
        "owner_language": "ja",
    }


async def test_only_the_owner_decides_on_joiners(databases: Databases) -> None:
    owner_id, joiner_id = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        business_id = await _new_business(client, owner_id)
        token = (await _invite(client, owner_id, business_id)).json()["token"]
        await _join(client, joiner_id, token)
        by_joiner = await _decide_joiner(client, joiner_id, business_id, joiner_id)
        listed_by_joiner = await client.get(
            f"/v1/businesses/{business_id}/join-requests",
            params={"user_id": str(joiner_id)},
            headers=CALLER,
        )
    assert (by_joiner.status_code, listed_by_joiner.status_code) == (403, 403)


async def test_the_owner_sees_who_waits_to_join(databases: Databases) -> None:
    owner_id, joiner_id = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        business_id = await _new_business(client, owner_id)
        token = (await _invite(client, owner_id, business_id)).json()["token"]
        await _join(client, joiner_id, token)
        listed = await client.get(
            f"/v1/businesses/{business_id}/join-requests",
            params={"user_id": str(owner_id)},
            headers=CALLER,
        )
    waiting = listed.json()["join_requests"]
    assert [(each["user_id"], each["display_name"]) for each in waiting] == [
        (str(joiner_id), "Joiner")
    ]


async def test_deciding_a_joiner_twice_finds_nothing_the_second_time(
    databases: Databases,
) -> None:
    owner_id, joiner_id = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        business_id = await _new_business(client, owner_id)
        token = (await _invite(client, owner_id, business_id)).json()["token"]
        await _join(client, joiner_id, token)
        first = await _decide_joiner(client, owner_id, business_id, joiner_id)
        second = await _decide_joiner(client, owner_id, business_id, joiner_id, approve=False)
    assert (first.status_code, second.status_code) == (200, 404)


async def test_joining_twice_tells_the_owner_once(databases: Databases) -> None:
    owner_id, joiner_id = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        business_id = await _new_business(client, owner_id)
        token = (await _invite(client, owner_id, business_id)).json()["token"]
        await _join(client, joiner_id, token)
        again = (await _join(client, joiner_id, token)).json()
    assert (again["status"], again["is_new"]) == ("already_member", False)


async def test_a_wrong_or_expired_invite_is_refused(databases: Databases) -> None:
    owner_id, joiner_id = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        business_id = await _new_business(client, owner_id)
        token = (await _invite(client, owner_id, business_id)).json()["token"]
        assert (await _join(client, joiner_id, "not-a-token")).status_code == 404
        async with databases.owner.begin() as connection:
            yesterday = datetime.now(UTC) - timedelta(days=1)
            await connection.execute(update(business_invites).values(expires_at=yesterday))
        assert (await _join(client, joiner_id, token)).json()["status"] == "invalid_invite"


async def test_a_declined_person_cannot_join(databases: Databases) -> None:
    owner_id, joiner_id = await add_person(databases.app), await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == joiner_id)
            .values(approval_status=ApprovalStatus.DECLINED)
        )
    async with ava_client(databases.app) as client:
        business_id = await _new_business(client, owner_id)
        token = (await _invite(client, owner_id, business_id)).json()["token"]
        assert (await _join(client, joiner_id, token)).json()["status"] == "unknown_user"


async def test_ava_keeps_the_invite_tokens_hash_not_the_token(databases: Databases) -> None:
    owner_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        business_id = await _new_business(client, owner_id)
        token = (await _invite(client, owner_id, business_id)).json()["token"]
    async with databases.owner.connect() as connection:
        stored = (await connection.scalars(select(business_invites.c.token_hash))).all()
    assert len(stored) == 1
    assert token not in stored[0]


async def test_declining_a_member_forgets_their_name(databases: Databases) -> None:
    owner_id, joiner_id = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        business_id = await _new_business(client, owner_id)
        token = (await _invite(client, owner_id, business_id)).json()["token"]
        await _join(client, joiner_id, token)
        response = await _decide_joiner(client, owner_id, business_id, joiner_id, approve=False)
        assert response.status_code == 200
        assert await _draft_status(client, joiner_id, business_id) == (403, "not_a_member")
        assert (await _join(client, joiner_id, token)).json()["status"] == "requested"
    async with databases.owner.connect() as connection:
        names = await connection.scalar(select(func.count()).select_from(join_requests))
    assert names == 1  # only the new request; the declined one's name is gone


async def test_the_owners_businesses_are_listed(databases: Databases) -> None:
    owner_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        business_id = await _new_business(client, owner_id)
        response = await client.get(
            "/v1/businesses", params={"user_id": str(owner_id)}, headers=CALLER
        )
    assert response.json()["businesses"] == [
        {
            "business_id": business_id,
            "name": "Warung Test",
            "role": "owner",
            "business_status": "approved",
            "membership_status": "approved",
            "invites_open": True,  # plans unset (D131)
        }
    ]
