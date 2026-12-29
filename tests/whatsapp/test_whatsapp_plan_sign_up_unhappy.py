"""What can get in the way of signing up in the WhatsApp chat (D148). Each time: no request
nobody meant, no draft saved by a "ya" about the plan, and a reply that says what to do."""

from collections.abc import AsyncGenerator
from dataclasses import replace

import httpx
import pytest

from ava.payments.requests import SIGN_UPS_PER_DAY
from ava.payments.setup import PaymentsSetup
from ava_client import AvaClient
from ava_client.payments import PlanPayments
from ava_client.whatsapp import WhatsApp
from bot.lines_id import ID as BOT_ID
from bot.plan_lines import PLAN_LINES
from whatsapp import plan_state
from whatsapp.lines import LINES
from whatsapp.plan_sign_up_lines import PLAN_SIGN_UP_LINES

from ..conftest import Databases
from ..support.ava_client import admin_headers
from ..support.payments import STARTS_ON, switch_plans
from ..support.plan_chats import PayingPerson
from ..support.whatsapp_fixtures import text_event
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_plan import PlanTalk
from ..support.whatsapp_talk import talk

ID, PLAN_ID = PLAN_SIGN_UP_LINES["id"], PLAN_LINES["id"]
MADE = ID.made.partition("{months}")[0]
PRICED = ID.confirm.format(months=3, amount="Rp120.000", yes="ya", cancel="batal")
SAVED = BOT_ID.saved_heading


@pytest.fixture
async def plan(databases: Databases) -> AsyncGenerator[PlanTalk]:
    user_id, lid = await connected_person(databases.app)
    person = PayingPerson(databases, user_id)
    await person.can_sign_up()
    async with talk(databases.app, is_paying=True) as chat:
        yield PlanTalk(chat, lid, person)


async def _is_told_the_price(plan: PlanTalk) -> None:
    await plan.say("perpanjang")
    assert await plan.say("3") == [PRICED]


# What is missing before anyone can sign up


async def test_without_an_email_it_says_to_add_one(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_paying=True) as chat:
        [said] = await chat.say(lid, "perpanjang")
    assert PLAN_ID.needs_email.format(web="web") in said


async def test_without_a_username_it_says_to_choose_one(plan: PlanTalk) -> None:
    await plan.person.has_username(None)
    assert PLAN_ID.needs_username in "\n".join(await plan.say("perpanjang"))


async def test_with_no_account_to_pay_to_it_says_paying_isnt_open(plan: PlanTalk) -> None:
    _set_payments(plan, PaymentsSetup(STARTS_ON))
    [said] = await plan.say("perpanjang")
    assert PLAN_ID.not_open_yet in said


async def test_with_a_request_open_it_says_where_that_one_stands(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    said = "\n".join(await plan.say("perpanjang"))
    assert PLAN_ID.to_pay.format(months=1, amount="Rp40.000", web="web") in said


async def test_while_plans_are_off_nobody_is_asked_about_one(plan: PlanTalk) -> None:
    _plans_go_off(plan)
    said = "\n".join(await plan.say("perpanjang"))
    assert ID.which_length not in said and "Pribadi" not in said


# What changed between the price and "ya"


async def test_a_request_opened_on_the_web_meanwhile_stays_the_only_one(plan: PlanTalk) -> None:
    await _is_told_the_price(plan)
    await plan.person.signs_up()
    said = "\n".join(await plan.say("ya"))
    assert PLAN_ID.to_pay.format(months=1, amount="Rp40.000", web="web") in said
    assert await plan.person.requests() == 1


async def test_a_paused_account_is_told_so_and_nothing_is_made(plan: PlanTalk) -> None:
    await _is_told_the_price(plan)
    path = f"/v1/admin/people/{plan.person.payer.user_id}/freeze"
    await plan.chat.ava.post(path, json={"reason": "asked"}, headers=admin_headers())
    assert BOT_ID.frozen in await plan.say("ya")
    assert await plan.person.requests() == 0


async def test_plans_switched_off_meanwhile_make_nothing(plan: PlanTalk) -> None:
    await _is_told_the_price(plan)
    _plans_go_off(plan)
    assert await plan.say("ya") == [PLAN_ID.not_open_yet]


async def test_past_the_days_sign_ups_it_says_to_wait(plan: PlanTalk) -> None:
    for _ in range(SIGN_UPS_PER_DAY):
        await plan.person.signs_up_and_cancels()
    await _is_told_the_price(plan)
    assert await plan.say("ya") == [ID.too_many]
    assert await plan.person.requests() == SIGN_UPS_PER_DAY


async def test_when_ava_fails_the_question_stays_open(
    plan: PlanTalk, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _is_told_the_price(plan)
    with monkeypatch.context() as patched:
        patched.setattr(PlanPayments, "sign_up", _unreachable)
        assert await plan.say("ya") == [ID.failed]
    assert (await plan.say("ya"))[0].startswith(MADE)


async def test_a_link_that_fails_still_says_the_request_is_made(
    plan: PlanTalk, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _is_told_the_price(plan)
    monkeypatch.setattr(AvaClient, "signin_link", _unreachable)
    [said] = await plan.say("ya")
    assert said.startswith(MADE) and said.endswith(ID.link_failed.format(web="web"))


# Answers that aren't "ya"


@pytest.mark.parametrize("answer", ["5", "5 bulan", "0", "24"])
async def test_a_length_yosan_doesnt_sell_gets_the_list_again(plan: PlanTalk, answer: str) -> None:
    await plan.say("perpanjang")
    [said] = await plan.say(answer)
    assert said.startswith(f"{ID.not_sold} {ID.which_length}")
    assert await plan.say("3") == [PRICED]


@pytest.mark.parametrize("answer", ["batal", "tidak"])
async def test_no_ends_it_and_keeps_a_waiting_draft(plan: PlanTalk, answer: str) -> None:
    await plan.say("kopi 35rb")
    await _is_told_the_price(plan)
    assert await plan.say(answer) == [ID.not_made]
    assert SAVED in (await plan.say("ya"))[0]
    assert await plan.person.requests() == 0


async def test_batal_ends_the_question_of_how_long(plan: PlanTalk) -> None:
    await plan.say("perpanjang")
    assert await plan.say("batal") == [ID.not_made]


async def test_batal_once_it_is_made_says_where_to_cancel(plan: PlanTalk) -> None:
    await _is_told_the_price(plan)
    await plan.say("ya")
    assert await plan.say("batal") == [ID.to_cancel.format(web="web")]


async def test_another_message_closes_the_question(plan: PlanTalk) -> None:
    await _is_told_the_price(plan)
    await plan.say("kopi 35rb")
    assert SAVED in (await plan.say("ya"))[0]
    assert await plan.person.requests() == 0


async def test_a_photo_closes_the_question(plan: PlanTalk) -> None:
    await _is_told_the_price(plan)
    await plan.photo("kopi 35rb")
    await plan.say("ya")
    assert await plan.person.requests() == 0


async def test_a_deletion_asked_meanwhile_closes_the_question(plan: PlanTalk) -> None:
    await _is_told_the_price(plan)
    await plan.say("hapus data")
    await plan.say("batal")
    await plan.say("ya")
    assert await plan.person.requests() == 0


async def test_after_the_price_a_number_alone_is_an_amount(plan: PlanTalk) -> None:
    await _is_told_the_price(plan)
    said = await plan.say("6")
    assert not any("Pribadi" in text for text in said)


# "ya" with a draft waiting, and "ya" too often or too late


async def test_ya_to_the_price_leaves_the_waiting_draft_alone(plan: PlanTalk) -> None:
    await plan.say("kopi 35rb")
    await _is_told_the_price(plan)
    assert (await plan.say("ya"))[0].startswith(MADE)
    assert SAVED in (await plan.say("simpan"))[0]


async def test_simpan_saves_the_draft_and_signs_nobody_up(plan: PlanTalk) -> None:
    await plan.say("kopi 35rb")
    await _is_told_the_price(plan)
    assert SAVED in (await plan.say("simpan"))[0]
    assert await plan.person.requests() == 0


async def test_ya_to_how_long_asks_again_and_saves_nothing(plan: PlanTalk) -> None:
    await plan.say("kopi 35rb")
    [asked] = await plan.say("perpanjang")
    assert await plan.say("ya") == [asked]


async def test_a_second_ya_says_where_the_request_stands(plan: PlanTalk) -> None:
    await plan.say("kopi 35rb")
    await _is_told_the_price(plan)
    await plan.say("ya")
    said = await plan.say("ya")
    assert PLAN_ID.to_pay.format(months=3, amount="Rp120.000", web="web") in said
    assert await plan.person.requests() == 1


async def test_a_late_ya_makes_nothing_and_saves_nothing(
    plan: PlanTalk, monkeypatch: pytest.MonkeyPatch
) -> None:
    await plan.say("kopi 35rb")
    await _is_told_the_price(plan)
    monkeypatch.setattr(plan_state, "QUESTION_SECONDS", 0)
    assert await plan.say("ya") == [ID.too_late]
    assert await plan.person.requests() == 0


async def test_a_late_length_is_an_amount(plan: PlanTalk, monkeypatch: pytest.MonkeyPatch) -> None:
    await plan.say("perpanjang")
    monkeypatch.setattr(plan_state, "QUESTION_SECONDS", 0)
    assert await plan.say("3") != [PRICED]


async def test_after_a_restart_ya_says_nothing_is_open(
    databases: Databases, plan: PlanTalk
) -> None:
    await _is_told_the_price(plan)
    async with talk(databases.app, is_paying=True) as restarted:
        assert await restarted.say(plan.lid, "ya") == [LINES["id"].nothing_open]
    assert await plan.person.requests() == 0


async def test_the_same_ya_delivered_twice_makes_one_request_and_one_reply(
    plan: PlanTalk,
) -> None:
    await _is_told_the_price(plan)
    event = text_event(plan.lid, "ya", message_id="false_made_up@lid_YA")
    assert (await plan.chat.send(event))[0].startswith(MADE)
    assert await plan.chat.send(event) == []
    assert await plan.person.requests() == 1


@pytest.mark.parametrize(("answer", "said"), [("3", PRICED), ("batal", ID.not_made)])
async def test_an_answer_whose_reply_failed_answers_the_same_question_again(
    plan: PlanTalk, monkeypatch: pytest.MonkeyPatch, answer: str, said: str
) -> None:
    await plan.say("kopi 35rb")
    await plan.say("perpanjang")
    event = text_event(plan.lid, answer, message_id="false_made_up@lid_RETRIED")
    with monkeypatch.context() as patched:
        patched.setattr(WhatsApp, "first_summary", _broken)
        assert (await plan.chat.post(event)).status_code == 500
    assert await plan.chat.send(event) == [said]


async def test_a_ya_whose_reply_failed_says_where_the_request_stands(
    plan: PlanTalk, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _is_told_the_price(plan)
    event = text_event(plan.lid, "ya", message_id="false_made_up@lid_RETRIED")
    with monkeypatch.context() as patched:
        patched.setattr(WhatsApp, "first_summary", _broken)
        assert (await plan.chat.post(event)).status_code == 500
    said = await plan.chat.send(event)
    assert PLAN_ID.to_pay.format(months=3, amount="Rp120.000", web="web") in said
    assert await plan.person.requests() == 1


async def _unreachable(*_: object) -> None:
    raise httpx.ConnectError("Ava blipped")


async def _broken(*_: object) -> None:
    """Fails the reply itself: a summary that can't be read no longer does (bug 200)."""
    raise RuntimeError("unexpected")


def _plans_go_off(plan: PlanTalk) -> None:
    assert plan.chat.ava_app is not None
    switch_plans(plan.chat.ava_app, False)


def _set_payments(plan: PlanTalk, payments: PaymentsSetup) -> None:
    assert plan.chat.ava_app is not None
    plan.chat.ava_app.state.ava = replace(plan.chat.ava_app.state.ava, payments=payments)
