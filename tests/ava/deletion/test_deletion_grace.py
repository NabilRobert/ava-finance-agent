"""During the 3-day grace period after asking to be deleted, Ava uses nothing of the owner's
(phase 4, 7): the routes outside the gates refuse too, and no daily summary goes out. And
nobody can be deleted, or marked as sent a summary, who doesn't exist."""

import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import update

from ava.agreement import CURRENT_VERSION
from ava.agreement.acceptance import record_acceptance
from ava.content.tables import users
from ava.entries.daily_summary import due_summaries
from ava.metadata.vocabulary import AgreementChannel

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, add_person, ava_client

CALLER = {"X-Caller-Key": CALLER_KEY}
NOT_FOUND = 404
JAKARTA_SECOND_MINUTE = datetime(2026, 12, 7, 17, 2, tzinfo=UTC)  # 00:02 on the 8th in Jakarta


async def _on_telegram(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(telegram_user_id=int(uuid.uuid4().int % 10**9), time_zone="Asia/Jakarta")
        )
        await record_acceptance(
            connection, user_id, CURRENT_VERSION, AgreementChannel.BOT, datetime.now(UTC)
        )


async def _ask_to_delete(client: httpx.AsyncClient, kind: str, owner_id: uuid.UUID) -> None:
    body = {"owner_kind": kind, "owner_id": str(owner_id)}
    response = await client.post("/v1/deletions", json=body, headers=CALLER)
    assert response.json()["status"] == "pending"


async def test_settings_and_sign_in_links_are_refused_while_deletion_waits(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    await _on_telegram(databases, me)
    async with ava_client(databases.app) as client:
        await _ask_to_delete(client, "user", me)
        responses = [
            await client.put(
                f"/v1/people/{me}/daily-summary", json={"is_enabled": False}, headers=CALLER
            ),
            await client.put(
                f"/v1/people/{me}/home-currency", json={"home_currency": "JPY"}, headers=CALLER
            ),
            await client.post(f"/v1/people/{me}/signin-links", headers=CALLER),
        ]
    assert [response.status_code for response in responses] == [NOT_FOUND] * len(responses)


async def test_a_business_waiting_to_be_deleted_makes_no_invites_and_takes_no_joiners(
    databases: Databases,
) -> None:
    business_id = uuid.uuid4()
    owner = await add_person(databases.app, business_id=business_id)
    joiner = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        token = (
            await client.post(
                f"/v1/businesses/{business_id}/invites",
                json={"user_id": str(owner)},
                headers=CALLER,
            )
        ).json()["token"]
        await _ask_to_delete(client, "business", business_id)
        invite = await client.post(
            f"/v1/businesses/{business_id}/invites", json={"user_id": str(owner)}, headers=CALLER
        )
        joined = await client.post(
            "/v1/businesses/join",
            json={"user_id": str(joiner), "token": token, "display_name": "Bo"},
            headers=CALLER,
        )
    assert invite.status_code == 403
    assert (joined.status_code, joined.json()["status"]) == (NOT_FOUND, "invalid_invite")


async def test_a_person_waiting_to_be_deleted_cant_join_a_business(databases: Databases) -> None:
    business_id = uuid.uuid4()
    owner = await add_person(databases.app, business_id=business_id)
    joiner = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        token = (
            await client.post(
                f"/v1/businesses/{business_id}/invites",
                json={"user_id": str(owner)},
                headers=CALLER,
            )
        ).json()["token"]
        await _ask_to_delete(client, "user", joiner)
        joined = await client.post(
            "/v1/businesses/join",
            json={"user_id": str(joiner), "token": token, "display_name": "Bo"},
            headers=CALLER,
        )
    assert joined.json()["status"] == "unknown_user"


async def test_no_daily_summary_goes_to_someone_waiting_to_be_deleted(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    await _on_telegram(databases, me)
    async with ava_client(databases.app) as client:
        await _ask_to_delete(client, "user", me)
    async with databases.app.begin() as connection:
        due = await due_summaries(connection, JAKARTA_SECOND_MINUTE, starts_on=None)
    assert me not in {summary.user_id for summary in due}


async def test_deleting_or_marking_a_summary_for_nobody_is_a_404(databases: Databases) -> None:
    nobody = str(uuid.uuid4())
    async with ava_client(databases.app) as client:
        deletion = await client.post(
            "/v1/deletions", json={"owner_kind": "user", "owner_id": nobody}, headers=CALLER
        )
        sent = await client.post(
            f"/v1/daily-summaries/{nobody}/sent", json={"day": "2026-12-07"}, headers=CALLER
        )
    assert (deletion.status_code, sent.status_code) == (NOT_FOUND, NOT_FOUND)
