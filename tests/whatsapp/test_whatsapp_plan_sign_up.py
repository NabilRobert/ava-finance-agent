"""Signing up for Pribadi and renewing it in the WhatsApp chat (D148): the length, the
price, "ya", and what an answer can be. What gets in the way is in
test_whatsapp_plan_sign_up_unhappy.py."""

import re
from collections.abc import AsyncGenerator

import pytest

from ava.parsing.plan_questions import read_plan_question
from bot.language import LANGUAGES, Language
from whatsapp.plan_messages import SIGN_UP_TOPICS
from whatsapp.plan_sign_up_lines import PLAN_SIGN_UP_LINES

from ..conftest import Databases
from ..support.payments import FAKE_NAME, FAKE_NUMBER, FAKE_PROVIDER
from ..support.plan_chats import PayingPerson
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_plan import PlanTalk
from ..support.whatsapp_talk import talk

ID = PLAN_SIGN_UP_LINES["id"]
THREE_MONTHS = ID.confirm.format(months=3, amount="Rp120.000", yes="ya", cancel="batal")


@pytest.fixture
async def plan(databases: Databases) -> AsyncGenerator[PlanTalk]:
    """Someone with an email and a username, on Gratis or their free month."""
    user_id, lid = await connected_person(databases.app)
    person = PayingPerson(databases, user_id)
    await person.can_sign_up()
    async with talk(databases.app, is_paying=True) as chat:
        yield PlanTalk(chat, lid, person)


async def test_a_length_gets_its_price_and_ya_makes_the_request(plan: PlanTalk) -> None:
    assert await plan.say("perpanjang 3 bulan") == [THREE_MONTHS]
    assert await plan.person.requests() == 0
    said = await plan.say("ya")
    assert said[0] == ID.made.format(months=3, amount="Rp120.000")
    made = await plan.person.newest()
    assert (made.months, made.amount_minor, made.state) == (3, 120_000, "waiting_payment")


async def test_the_reply_links_to_the_paket_page_and_never_names_the_account(
    plan: PlanTalk,
) -> None:
    await plan.say("perpanjang 3 bulan")
    _, link, code = await plan.say("ya")
    assert "/plan#signin=" in link and code in plan.chat.waha.texts
    everything = "\n".join(plan.chat.waha.texts)
    assert not any(secret in everything for secret in (FAKE_NUMBER, FAKE_NAME, FAKE_PROVIDER))


@pytest.mark.parametrize("words", ["daftar pribadi", "perpanjang"])
async def test_without_a_length_every_one_is_offered_with_its_price(
    plan: PlanTalk, words: str
) -> None:
    [said] = await plan.say(words)
    for months, amount in ((1, "Rp40.000"), (3, "Rp120.000"), (6, "Rp240.000"), (12, "Rp480.000")):
        assert ID.length.format(months=months, amount=amount) in said


@pytest.mark.parametrize("answer", ["3", "3 bulan", "\uff13"])
async def test_the_answer_to_how_long_is_a_length(plan: PlanTalk, answer: str) -> None:
    await plan.say("perpanjang")
    assert await plan.say(answer) == [THREE_MONTHS]


async def test_after_the_price_another_length_gets_its_own_price(plan: PlanTalk) -> None:
    await plan.say("perpanjang 6 bulan")
    assert await plan.say("3 bulan") == [THREE_MONTHS]
    await plan.say("ya")
    assert (await plan.person.newest()).months == 3


async def test_a_plan_that_is_on_is_renewed_the_same_way(plan: PlanTalk) -> None:
    await plan.person.is_on()
    assert ID.to_renew in "\n".join(await plan.say("paket"))
    await plan.say("perpanjang 3 bulan")
    await plan.say("ya")
    assert await plan.person.requests() == 2


async def test_the_proof_can_follow_at_once(plan: PlanTalk) -> None:
    await plan.say("perpanjang 3 bulan")
    await plan.say("ya")
    await plan.photo("sudah transfer")
    assert (await plan.person.newest()).state == "proof_sent"


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_lines_that_say_what_to_send_name_words_yosan_reads(language: Language) -> None:
    lines = PLAN_SIGN_UP_LINES[language]
    for line in (lines.to_sign_up, lines.to_renew, lines.too_late):
        quoted = re.search("[“「](.+?)[”」]", line)
        assert quoted is not None
        asked = read_plan_question(quoted.group(1))
        assert asked is not None and asked.topic in SIGN_UP_TOPICS
