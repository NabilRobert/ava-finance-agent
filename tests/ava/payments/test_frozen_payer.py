"""Someone frozen for not paying can pay their way out (D160): every step to a payment is open
to them, and from the approval on there is no day on which they can't record (bugs 268, 272).
The web, WhatsApp and Telegram all take these steps through the same Ava routes."""

from contextlib import AbstractAsyncContextManager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import httpx

from ava.plans.plan_on import plan_on

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.payments import (
    PLANS_ON,
    STARTS_ON,
    Payer,
    add_payer,
    add_yosan_username,
    approved,
    decide,
    post_sign_up,
    send_code,
    send_proof,
    set_contact_number,
)
from ...support.scripted_model import failing_model, services_with

MADE_UP_NUMBER = "0812-0000-0099"
MADE_UP_USERNAME = "contohbeku"


def _frozen_ava(databases: Databases) -> AbstractAsyncContextManager[httpx.AsyncClient]:
    """Plans and payments on, so the gate sees who is frozen for not paying."""
    services = replace(services_with(failing_model()), plans_start_on=STARTS_ON)
    return ava_client(databases.app, services, payments=PLANS_ON)


async def _frozen_with_nothing_given(databases: Databases) -> Payer:
    """Joined in October 2026, so frozen since November; no username or number yet."""
    payer = await add_payer(databases)
    await add_yosan_username(databases, payer.user_id, None)
    await set_contact_number(databases, payer.user_id, None)
    return payer


async def _records(client: httpx.AsyncClient, payer: Payer) -> bool:
    """Whether a route that records lets them in (a topic is the smallest)."""
    body = {"user_id": str(payer.user_id), "channel": "telegram"}
    response = await client.post("/v1/chat/topics", json=body, headers=headers())
    return response.status_code == HTTPStatus.OK


async def test_a_frozen_person_with_nothing_given_signs_up_and_pays(databases: Databases) -> None:
    payer = await _frozen_with_nothing_given(databases)
    base = f"/v1/people/{payer.user_id}"
    async with _frozen_ava(databases) as client:
        assert not await _records(client, payer)
        named = await client.post(
            f"{base}/username", json={"username": MADE_UP_USERNAME}, headers=headers()
        )
        numbered = await client.put(
            f"{base}/contact-number", json={"number": MADE_UP_NUMBER}, headers=headers()
        )
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        await send_proof(client, payer)
        while_checked = await _records(client, payer)
        await decide(client, request_id, "approve")
        once_approved = await _records(client, payer)
        await send_code(client, payer, None)
        once_on = await _records(client, payer)
    assert (named.status_code, numbered.status_code) == (200, 200)
    assert (while_checked, once_approved, once_on) == (True, True, True)


async def test_an_approval_left_without_its_code_begins_by_itself(databases: Databases) -> None:
    payer = await add_payer(databases)  # frozen, with what a sign-up needs
    await approved(databases, payer, datetime.now(UTC) - timedelta(days=4))
    async with _frozen_ava(databases) as client:
        may_record = await _records(client, payer)
    async with databases.app.connect() as connection:
        today = await plan_on(connection, payer.user_id, datetime.now(UTC), STARTS_ON)
    assert may_record and today is not None and today.reason == "paid"


async def test_a_frozen_person_can_close_the_reminder_pop_up(databases: Databases) -> None:
    payer = await add_payer(databases)
    body = {"user_id": str(payer.user_id), "kind": "last_day", "ends_on": "2026-11-01"}
    async with _frozen_ava(databases) as client:
        response = await client.post("/v1/plan/reminder-seen", json=body, headers=headers())
    assert response.json() == {"status": "seen"}
