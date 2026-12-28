"""Signing up for a paid plan (D132): what it needs, the one open request, and the bank
details, which only someone with something to pay may see."""

import asyncio
from datetime import date

import pytest

from ava.payments.setup import PaymentsSetup

from ...conftest import Databases
from ...support.ava_client import add_person, headers
from ...support.payments import (
    FAKE_ACCOUNT,
    FAKE_NAME,
    FAKE_NUMBER,
    FAKE_PROVIDER,
    PLANS_ON,
    STARTS_ON,
    Payer,
    add_payer,
    decide,
    paying_ava,
    post_sign_up,
    request_states,
    send_proof,
)

PAY_TO = {"number": FAKE_NUMBER, "name": FAKE_NAME, "provider": FAKE_PROVIDER, "qr_url": None}
PLANS_OFF = [None, date(2999, 1, 1)]


async def test_signing_up_opens_a_request_at_the_catalogues_price(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        response = await post_sign_up(client, payer, months=3)
    opened = response.json()
    assert (response.status_code, opened["state"]) == (201, "waiting_payment")
    assert (opened["amount_minor"], opened["currency"], opened["months"]) == (120_000, "IDR", 3)
    assert (opened["code"], opened["starts_by"], opened["active_until"]) == (None, None, None)
    assert opened["proofs_left"] == 3


@pytest.mark.parametrize("starts_on", PLANS_OFF)
async def test_every_route_of_a_persons_is_missing_while_plans_are_off(
    databases: Databases, starts_on: date | None
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases, PaymentsSetup(starts_on, FAKE_ACCOUNT)) as client:
        answers = [
            await client.get(payer.path, headers=headers()),
            await post_sign_up(client, payer),
            await client.delete(payer.path, headers=headers()),
            await send_proof(client, payer),
            await client.post(f"{payer.path}/activation", json={"code": None}, headers=headers()),
        ]
    assert [answer.status_code for answer in answers] == [404] * 5
    assert await request_states(databases, payer) == []


async def test_without_an_email_a_person_is_told_to_add_one(databases: Databases) -> None:
    payer = Payer(await add_person(databases.app))
    async with paying_ava(databases) as client:
        response = await post_sign_up(client, payer)
        mine = (await client.get(payer.path, headers=headers())).json()
    assert response.status_code == 409
    assert response.json() == {"status": "refused", "reason": "needs_email"}
    assert (mine["request"], mine["has_email"], mine["can_pay"]) == (None, False, True)


async def test_with_no_bank_details_nobody_can_sign_up(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases, PaymentsSetup(STARTS_ON, None)) as client:
        response = await post_sign_up(client, payer)
        mine = (await client.get(payer.path, headers=headers())).json()
    assert (response.status_code, response.json()["reason"]) == (409, "payment_unavailable")
    assert (mine["can_pay"], mine["pay_to"]) == (False, None)


async def test_a_second_request_is_refused_while_one_is_open(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        await post_sign_up(client, payer)
        again = await post_sign_up(client, payer)
    assert (again.status_code, again.json()["reason"]) == (409, "already_open")


async def test_two_sign_ups_at_once_open_one_request(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        both = await asyncio.gather(post_sign_up(client, payer), post_sign_up(client, payer))
    assert sorted(each.status_code for each in both) == [201, 409]
    assert len(await request_states(databases, payer)) == 1


async def test_a_cancelled_request_makes_room_for_a_new_one(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        await post_sign_up(client, payer)
        cancelled = await client.delete(payer.path, headers=headers())
        again = await post_sign_up(client, payer, months=2)
    assert (cancelled.status_code, cancelled.json()["state"]) == (200, "cancelled")
    assert again.status_code == 201
    assert await request_states(databases, payer) == ["cancelled", "waiting_payment"]


async def test_cancelling_nothing_says_so(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        response = await client.delete(payer.path, headers=headers())
    assert (response.status_code, response.json()["reason"]) == (409, "no_open_request")


async def test_an_approved_request_cant_be_cancelled(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        await send_proof(client, payer)
        await decide(client, request_id, "approve")
        response = await client.delete(payer.path, headers=headers())
    assert (response.status_code, response.json()["reason"]) == (409, "already_approved")


async def test_the_bank_details_show_only_while_there_is_something_to_pay(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    seen: dict[str, object] = {}
    async with paying_ava(databases) as client:

        async def look(when: str) -> None:
            response = await client.get(payer.path, headers=headers())
            assert response.headers["cache-control"] == "private, no-store"
            seen[when] = response.json()["pay_to"]

        await look("before")
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        await look("waiting")
        await send_proof(client, payer)
        await look("proof sent")
        await decide(client, request_id, "reject", {"reason": "Fotonya buram"})
        await look("rejected")
        await client.delete(payer.path, headers=headers())
        await look("cancelled")
    assert seen == {
        "before": None,
        "waiting": PAY_TO,
        "proof sent": None,
        "rejected": PAY_TO,
        "cancelled": None,
    }


@pytest.mark.parametrize(
    "body",
    [
        {"plan": "gratis", "months": 1},
        {"plan": "usaha", "months": 1},
        {"plan": "pribadi", "months": 0},
        {"plan": "pribadi", "months": 13},
        {"plan": "pribadi"},
    ],
)
async def test_a_plan_or_a_length_nobody_sells_is_refused(
    databases: Databases, body: dict[str, object]
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases, PLANS_ON) as client:
        response = await client.post(payer.path, json=body, headers=headers())
    assert response.status_code == 422
