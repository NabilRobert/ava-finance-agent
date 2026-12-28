"""No invites in a business made after plans started (D131), while Usaha is hidden. One made
before keeps its invites, and with plans unset or starting later nothing changes."""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import httpx
from sqlalchemy import update

from ava.content.tables import businesses

from ...conftest import Databases
from ...support.ava_client import add_person, admin_headers, ava_client, headers
from ...support.scripted_model import failing_model, services_with

TODAY = datetime.now(UTC).date()
STARTED = TODAY - timedelta(days=30)


async def _invite_in_a_new_business(
    databases: Databases, starts_on: date | None, made: datetime | None = None
) -> httpx.Response:
    """Makes a business as the admin does, optionally dated `made`, then asks for an invite."""
    owner = await add_person(databases.app)
    services = replace(services_with(failing_model()), plans_start_on=starts_on)
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(owner), "name": "Warung Test"}
        business = await client.post("/v1/businesses", json=body, headers=admin_headers())
        business_id = uuid.UUID(business.json()["business_id"])
        if made is not None:
            async with databases.owner.begin() as connection:
                dated = update(businesses).where(businesses.c.business_id == business_id)
                await connection.execute(dated.values(created_at=made))
        path = f"/v1/businesses/{business_id}/invites"
        return await client.post(path, json={"user_id": str(owner)}, headers=headers())


async def test_a_business_made_after_plans_started_gets_no_invite(databases: Databases) -> None:
    refused = await _invite_in_a_new_business(databases, STARTED)
    assert (refused.status_code, refused.json()["reason"]) == (403, "invites_off")


async def test_a_business_made_before_plans_started_still_invites(databases: Databases) -> None:
    before = datetime.now(UTC) - timedelta(days=60)
    assert (await _invite_in_a_new_business(databases, STARTED, before)).status_code == 200


async def test_with_plans_unset_a_new_business_invites(databases: Databases) -> None:
    assert (await _invite_in_a_new_business(databases, None)).status_code == 200


async def test_with_plans_starting_later_a_new_business_invites(databases: Databases) -> None:
    later = TODAY + timedelta(days=30)
    assert (await _invite_in_a_new_business(databases, later)).status_code == 200


async def _join_with_a_link_made_while_plans_were_off(
    databases: Databases, starts_on: date | None
) -> httpx.Response:
    """A link made before the start day was set (the deploy's own day), used once it is."""
    made = await _invite_in_a_new_business(databases, None)
    joiner = await add_person(databases.app)
    services = replace(services_with(failing_model()), plans_start_on=starts_on)
    body = {"user_id": str(joiner), "token": made.json()["token"], "display_name": "Sari"}
    async with ava_client(databases.app, services) as client:
        return await client.post("/v1/businesses/join", json=body, headers=headers())


async def test_an_older_link_into_a_newer_business_lets_nobody_join(databases: Databases) -> None:
    refused = await _join_with_a_link_made_while_plans_were_off(databases, STARTED)
    assert (refused.status_code, refused.json()["status"]) == (403, "invites_off")


async def test_with_plans_unset_the_same_link_still_lets_people_join(
    databases: Databases,
) -> None:
    joined = await _join_with_a_link_made_while_plans_were_off(databases, None)
    assert (joined.status_code, joined.json()["status"]) == (200, "requested")


async def _invites_open(databases: Databases, starts_on: date | None) -> bool:
    """What the business list says of a business made today."""
    owner = await add_person(databases.app)
    services = replace(services_with(failing_model()), plans_start_on=starts_on)
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(owner), "name": "Warung Test"}
        await client.post("/v1/businesses", json=body, headers=admin_headers())
        listed = await client.get(
            "/v1/businesses", params={"user_id": str(owner)}, headers=headers()
        )
    [business] = listed.json()["businesses"]
    return business["invites_open"]


async def test_the_business_list_says_a_newer_business_cannot_invite(
    databases: Databases,
) -> None:
    assert await _invites_open(databases, STARTED) is False
    assert await _invites_open(databases, None) is True


async def _decide_a_request_made_while_plans_were_off(
    databases: Databases, approve: bool, made: datetime | None = None
) -> httpx.Response:
    """Someone asked to join before the start day was set; the owner decides after (bug 180)."""
    owner, joiner = await add_person(databases.app), await add_person(databases.app)
    plans_off = replace(services_with(failing_model()), plans_start_on=None)
    async with ava_client(databases.app, plans_off) as client:
        body = {"user_id": str(owner), "name": "Warung Test"}
        made_now = await client.post("/v1/businesses", json=body, headers=admin_headers())
        business_id = made_now.json()["business_id"]
        if made is not None:
            async with databases.owner.begin() as connection:
                dated = update(businesses).where(businesses.c.business_id == business_id)
                await connection.execute(dated.values(created_at=made))
        path = f"/v1/businesses/{business_id}/invites"
        link = await client.post(path, json={"user_id": str(owner)}, headers=headers())
        asked = {"user_id": str(joiner), "token": link.json()["token"], "display_name": "Sari"}
        await client.post("/v1/businesses/join", json=asked, headers=headers())
    plans_on = replace(plans_off, plans_start_on=STARTED)
    decision = {"user_id": str(owner), "approve": approve}
    async with ava_client(databases.app, plans_on) as client:
        path = f"/v1/businesses/{business_id}/members/{joiner}"
        return await client.post(path, json=decision, headers=headers())


async def test_a_waiting_joiner_cannot_be_let_in_once_joining_is_closed(
    databases: Databases,
) -> None:
    refused = await _decide_a_request_made_while_plans_were_off(databases, approve=True)
    assert (refused.status_code, refused.json()["reason"]) == (403, "invites_off")


async def test_the_owner_can_still_turn_a_waiting_joiner_down(databases: Databases) -> None:
    declined = await _decide_a_request_made_while_plans_were_off(databases, approve=False)
    assert declined.status_code == 200


async def test_a_business_made_before_plans_started_still_lets_a_joiner_in(
    databases: Databases,
) -> None:
    before = datetime.now(UTC) - timedelta(days=60)
    let_in = await _decide_a_request_made_while_plans_were_off(databases, True, before)
    assert let_in.status_code == 200
