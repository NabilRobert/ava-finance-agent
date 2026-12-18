"""Changes that used to skip Yosan's gates (G3, G4): changing or discarding a draft, and
making an invite link, are refused like a new draft is; and a declined newcomer keeps no
name in a business's waiting list either (D36)."""

import uuid
from typing import Any

import httpx
from sqlalchemy import select, update

from ava.content.tables import join_requests, users
from ava.metadata.vocabulary import ApprovalStatus
from tests.ava_client import add_person, admin_headers, ava_client, headers
from tests.conftest import Databases

CALLER = {"X-Caller-Key": headers()["X-Caller-Key"]}
UNREGISTERED_TELEGRAM_ID = 777001  # a Telegram id on someone who hasn't accepted v-current


async def _approved_business(client: httpx.AsyncClient, owner_id: uuid.UUID) -> str:
    body = {"user_id": str(owner_id), "name": "Warung Test"}
    made = await client.post("/v1/businesses", json=body, headers=CALLER)
    business_id = str(made.json()["business_id"])
    path = f"/v1/admin/approvals/businesses/{business_id}"
    await client.post(path, json={"approve": True}, headers=admin_headers())
    return business_id


async def _invite(
    client: httpx.AsyncClient, user_id: uuid.UUID, business_id: str
) -> httpx.Response:
    path = f"/v1/businesses/{business_id}/invites"
    return await client.post(path, json={"user_id": str(user_id)}, headers=CALLER)


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID) -> str:
    body: dict[str, Any] = {"user_id": str(user_id), "text": "gula 20rb"}
    drafted = await client.post("/v1/entries/drafts", json=body, headers=headers())
    return str(drafted.json()["draft_id"])


async def test_someone_waiting_to_be_deleted_cannot_change_or_discard_a_draft(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        first, second = await _draft(client, me), await _draft(client, me)
        deletion = {"owner_kind": "user", "owner_id": str(me)}
        await client.post("/v1/deletions", json=deletion, headers=CALLER)
        body = {"user_id": str(me), "amount_minor": 1}
        changed = await client.patch(f"/v1/entries/drafts/{first}", json=body, headers=headers())
        params = {"user_id": str(me)}
        dropped = await client.delete(
            f"/v1/entries/drafts/{second}", params=params, headers=headers()
        )
    assert (changed.json()["status"], dropped.json()["status"]) == ("refused", "refused")


async def test_an_owner_who_owes_the_agreement_cannot_make_an_invite_link(
    databases: Databases,
) -> None:
    owner_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        business_id = await _approved_business(client, owner_id)
        async with databases.owner.begin() as connection:
            await connection.execute(
                update(users)
                .where(users.c.user_id == owner_id)
                .values(telegram_user_id=UNREGISTERED_TELEGRAM_ID)
            )
        invited = await _invite(client, owner_id, business_id)
    assert (invited.status_code, invited.json()["reason"]) == (403, "agreement_needed")


async def test_a_declined_newcomer_keeps_no_name_in_a_business_waiting_list(
    databases: Databases,
) -> None:
    owner_id, joiner_id = await add_person(databases.app), await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == joiner_id)
            .values(approval_status=ApprovalStatus.PENDING)
        )
    async with ava_client(databases.app) as client:
        business_id = await _approved_business(client, owner_id)
        token = (await _invite(client, owner_id, business_id)).json()["token"]
        body = {"user_id": str(joiner_id), "token": token, "display_name": "Nama", "username": "n"}
        await client.post("/v1/businesses/join", json=body, headers=CALLER)
        path = f"/v1/admin/approvals/users/{joiner_id}"
        await client.post(path, json={"approve": False}, headers=admin_headers())
        waiting = (await client.get("/v1/admin/approvals", headers=admin_headers())).json()
    async with databases.owner.connect() as connection:
        kept = await connection.scalars(
            select(join_requests.c.display_name).where(join_requests.c.user_id == joiner_id)
        )
        assert kept.all() == []
    assert waiting["members"] == []
