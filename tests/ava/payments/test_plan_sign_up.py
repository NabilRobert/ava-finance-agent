"""Signing up for a paid plan (D132): what it needs, the one open request, and the bank
details, which only someone with something to pay may see."""

import asyncio
from datetime import UTC, date, datetime, timedelta

import pytest

from ava.agreement import CURRENT_VERSION
from ava.metadata.vocabulary import RefusalReason
from ava.payments.requests import SIGN_UPS_PER_DAY, cancel
from ava.payments.setup import PaymentsSetup
from ava.request.gates import RefusedError

from ...conftest import Databases
from ...support.ava_client import OPERATOR_CONTACT, OPERATOR_NAME, add_person, headers
from ...support.payments import (
    FAKE_ACCOUNT,
    FAKE_NAME,
    FAKE_NUMBER,
    FAKE_PROVIDER,
    PLANS_ON,
    STARTS_ON,
    Payer,
    accept,
    add_payer,
    add_telegram,
    add_whatsapp,
    add_yosan_username,
    decide,
    paying_ava,
    post_sign_up,
    request_states,
    send_proof,
    signed_up,
)

PAY_TO = {"number": FAKE_NUMBER, "name": FAKE_NAME, "provider": FAKE_PROVIDER, "qr_url": None}
BEFORE_PAYMENTS = 10  # the last agreement that says nothing about paying (D139)
PLANS_OFF = [None, date(2999, 1, 1)]
NOON = datetime(2027, 3, 10, 5, tzinfo=UTC)  # in Jakarta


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


@pytest.mark.parametrize("channel", ["telegram", "whatsapp", "web"])
async def test_signing_up_needs_the_agreement_that_covers_payments(
    databases: Databases, channel: str
) -> None:
    payer = await add_payer(databases)
    if channel == "telegram":
        await add_telegram(databases, payer.user_id, "Contoh Orang", BEFORE_PAYMENTS)
    else:
        await accept(databases, payer.user_id, BEFORE_PAYMENTS)
    if channel == "whatsapp":
        await add_whatsapp(databases, payer.user_id)
    async with paying_ava(databases) as client:
        refused = await post_sign_up(client, payer)
        assert await request_states(databases, payer) == []
        await accept(databases, payer.user_id, CURRENT_VERSION)
        opened = await post_sign_up(client, payer)
    assert (refused.status_code, refused.json()["reason"]) == (403, "agreement_needed")
    assert opened.status_code == 201


async def test_without_an_email_a_person_is_told_to_add_one(databases: Databases) -> None:
    payer = Payer(await add_person(databases.app))
    async with paying_ava(databases) as client:
        response = await post_sign_up(client, payer)
        mine = (await client.get(payer.path, headers=headers())).json()
    assert response.status_code == 409
    assert response.json() == {"status": "refused", "reason": "needs_email"}
    assert (mine["request"], mine["has_email"], mine["can_pay"]) == (None, False, True)


async def test_without_a_username_a_person_is_told_to_choose_one(databases: Databases) -> None:
    payer = await add_payer(databases)
    await add_yosan_username(databases, payer.user_id, None)
    async with paying_ava(databases) as client:
        response = await post_sign_up(client, payer)
        mine = (await client.get(payer.path, headers=headers())).json()
    assert response.status_code == 409
    assert response.json() == {"status": "refused", "reason": "needs_username"}
    assert (mine["request"], mine["has_email"], mine["has_username"]) == (None, True, False)


@pytest.mark.parametrize("has_telegram", [False, True])
async def test_mine_says_whether_they_have_telegram(
    databases: Databases, has_telegram: bool
) -> None:
    """With no Telegram, Yosan can't write first, so the chats ask for "sudah bayar" (D160)."""
    payer = await add_payer(databases)
    if has_telegram:
        await add_telegram(databases, payer.user_id, "Citra Contoh", CURRENT_VERSION)
    async with paying_ava(databases) as client:
        mine = (await client.get(payer.path, headers=headers())).json()
    assert mine["has_telegram"] is has_telegram


async def test_once_a_username_is_chosen_the_sign_up_goes_on(databases: Databases) -> None:
    payer = await add_payer(databases)
    await add_yosan_username(databases, payer.user_id, None)
    async with paying_ava(databases) as client:
        await post_sign_up(client, payer)
        await add_yosan_username(databases, payer.user_id, "citra.contoh")
        opened = await post_sign_up(client, payer)
        mine = (await client.get(payer.path, headers=headers())).json()
    assert (opened.status_code, opened.json()["state"]) == (201, "waiting_payment")
    assert mine["has_username"] is True


async def test_the_request_names_who_runs_yosan_and_how_to_reach_them(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        mine = (await client.get(payer.path, headers=headers())).json()
    assert (mine["operator_name"], mine["operator_contact"]) == (OPERATOR_NAME, OPERATOR_CONTACT)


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
        again = await post_sign_up(client, payer, months=6)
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
        {"plan": "gratis", "months": 1},  # gone since D160
        {"plan": "usaha", "months": 1},
        {"plan": "pribadi", "months": 0},
        {"plan": "pribadi", "months": 2},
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


async def _signs_up_and_cancels_all_day(databases: Databases, payer: Payer, at: datetime) -> None:
    """As many sign-ups at that moment as a day allows, each one cancelled."""
    for _ in range(SIGN_UPS_PER_DAY):
        await signed_up(databases, payer, at)
        async with databases.app.begin() as connection:
            await cancel(connection, payer.user_id, at)


async def test_a_sixth_sign_up_in_a_day_is_refused(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        for _ in range(5):
            assert (await post_sign_up(client, payer)).status_code == 201
            assert (await client.delete(payer.path, headers=headers())).status_code == 200
        sixth = await post_sign_up(client, payer)
    assert (sixth.status_code, sixth.json()["reason"]) == (429, "rate_limited")
    assert await request_states(databases, payer) == ["cancelled"] * 5


async def test_sign_ups_count_for_24_hours(databases: Databases) -> None:
    payer = await add_payer(databases)
    await _signs_up_and_cancels_all_day(databases, payer, NOON)
    with pytest.raises(RefusedError) as refused:
        await signed_up(databases, payer, NOON + timedelta(hours=24))
    assert refused.value.reason == RefusalReason.RATE_LIMITED
    a_moment_later = await signed_up(databases, payer, NOON + timedelta(hours=24, seconds=1))
    assert a_moment_later.state == "waiting_payment"


async def test_someone_elses_sign_ups_dont_count(databases: Databases) -> None:
    payer, other = await add_payer(databases), await add_payer(databases)
    await _signs_up_and_cancels_all_day(databases, other, NOON)
    assert (await signed_up(databases, payer, NOON)).state == "waiting_payment"
