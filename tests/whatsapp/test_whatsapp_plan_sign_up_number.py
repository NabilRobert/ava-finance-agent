"""The contact number in the WhatsApp sign-up (D153): no request before there is one,
WhatsApp's number only offered, a typed one checked with the person, and digits never read
as an amount or an entry while it is asked. Every number is made up."""

import logging
from collections.abc import AsyncGenerator

import pytest
from sqlalchemy import select, update

from ava.content.contact_tables import contact_numbers
from ava.content.whatsapp_tables import whatsapp_accounts
from bot.language import LANGUAGES, Language
from bot.lines_id import ID as BOT_ID
from whatsapp import plan_state
from whatsapp.plan_sign_up_lines import PLAN_SIGN_UP_LINES
from whatsapp.plan_state import SignUpQuestion, SignUpStep
from whatsapp.words import Word, shown

from ..conftest import Databases
from ..support.ava_client import admin_headers
from ..support.payments import FAKE_CONTACT
from ..support.plan_chats import PayingPerson
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_plan import PlanTalk
from ..support.whatsapp_talk import talk

ID = PLAN_SIGN_UP_LINES["id"]
MADE = ID.made.partition("{months}")[0]
ASKED = ID.which_number.format(cancel="batal")
TYPED, OTHER = "0812-0000-0002", "+6281200000002"
SAVED = BOT_ID.saved_heading


def _offered(number: str) -> str:
    return ID.check_number.format(number=number, yes="ya", cancel="batal")


@pytest.fixture
async def plan(databases: Databases) -> AsyncGenerator[PlanTalk]:
    """Someone who can sign up but for the number, and whose WhatsApp gave none."""
    user_id, lid = await connected_person(databases.app)
    person = PayingPerson(databases, user_id)
    await person.can_sign_up()
    await person.has_contact_number(None)
    await _whatsapp_gives(person, None)
    async with talk(databases.app, is_paying=True) as chat:
        yield PlanTalk(chat, lid, person)


async def _whatsapp_gives(person: PayingPerson, phone: str | None) -> None:
    async with person.databases.owner.begin() as connection:
        await connection.execute(
            update(whatsapp_accounts)
            .where(whatsapp_accounts.c.user_id == person.payer.user_id)
            .values(phone=phone)
        )


async def _kept(plan: PlanTalk) -> str | None:
    async with plan.person.databases.owner.connect() as connection:
        return await connection.scalar(select(contact_numbers.c.number))


async def _says_ya_to_the_price(plan: PlanTalk) -> list[str]:
    await plan.say("perpanjang 3 bulan")
    return await plan.say("ya")


async def test_whatsapps_number_is_offered_and_kept_only_after_ya(plan: PlanTalk) -> None:
    await _whatsapp_gives(plan.person, FAKE_CONTACT.removeprefix("+"))
    assert await _says_ya_to_the_price(plan) == [_offered(FAKE_CONTACT)]
    assert (await _kept(plan), await plan.person.requests()) == (None, 0)
    assert (await plan.say("ya"))[0].startswith(MADE)
    assert (await _kept(plan), await plan.person.requests()) == (FAKE_CONTACT, 1)
    assert (await plan.person.newest()).months == 3


async def test_a_typed_number_is_checked_with_them_before_it_is_kept(plan: PlanTalk) -> None:
    assert await _says_ya_to_the_price(plan) == [ASKED]
    assert await plan.say(TYPED) == [_offered(OTHER)]
    assert (await _kept(plan), await plan.person.requests()) == (None, 0)
    assert (await plan.say("ya"))[0].startswith(MADE)
    assert await _kept(plan) == OTHER


async def test_someone_who_gave_one_is_not_asked_again(plan: PlanTalk) -> None:
    await plan.person.has_contact_number(OTHER)
    assert (await _says_ya_to_the_price(plan))[0].startswith(MADE)
    assert await _kept(plan) == OTHER


@pytest.mark.parametrize("no", ["bukan", "tidak"])
async def test_bukan_to_the_offered_number_asks_for_another(plan: PlanTalk, no: str) -> None:
    await _whatsapp_gives(plan.person, FAKE_CONTACT.removeprefix("+"))
    await _says_ya_to_the_price(plan)
    assert await plan.say(no) == [ASKED]
    assert await plan.say(TYPED) == [_offered(OTHER)]
    assert await plan.say("bukan") == [ASKED]  # a slip of the finger is typed again


@pytest.mark.parametrize("has_whatsapps", [True, False])
async def test_batal_ends_it_with_nothing_made_or_kept(plan: PlanTalk, has_whatsapps: bool) -> None:
    if has_whatsapps:
        await _whatsapp_gives(plan.person, FAKE_CONTACT.removeprefix("+"))
    await _says_ya_to_the_price(plan)
    assert await plan.say("batal") == [ID.not_made]
    assert (await _kept(plan), await plan.person.requests()) == (None, 0)


@pytest.mark.parametrize(
    ("typed", "why"),
    [
        ("3", "no_country"),
        ("40000", "no_country"),
        ("0812", "too_short"),
        ("+" + "6" * 16, "too_long"),
    ],
)
async def test_digits_are_never_an_amount_here_and_a_bad_number_says_why(
    plan: PlanTalk, typed: str, why: str
) -> None:
    await _says_ya_to_the_price(plan)
    problem = next(text for name, text in ID.number_problems.items() if name == why)
    assert await plan.say(typed) == [f"{problem} {ID.number_again.format(cancel='batal')}"]
    assert await plan.say(TYPED) == [_offered(OTHER)]  # the question stayed open


async def test_ya_after_a_bad_number_still_answers_the_one_offered(plan: PlanTalk) -> None:
    await _whatsapp_gives(plan.person, FAKE_CONTACT.removeprefix("+"))
    await _says_ya_to_the_price(plan)
    await plan.say("0812")
    await plan.say("ya")
    assert await _kept(plan) == FAKE_CONTACT


@pytest.mark.parametrize("typed", ["nomorku 0812-0000-0002", "ini +62 812 0000 0002 ya"])
async def test_a_number_in_a_sentence_is_read(plan: PlanTalk, typed: str) -> None:
    await _says_ya_to_the_price(plan)
    assert await plan.say(typed) == [_offered(OTHER)]


@pytest.mark.parametrize(
    "entry", ["kopi 20rb", "pulsa 0812-0000-0002 50rb", "beli rumah 625.000.000"]
)
async def test_an_entry_is_still_an_entry_and_closes_the_question(
    plan: PlanTalk, entry: str
) -> None:
    await _says_ya_to_the_price(plan)
    said = await plan.say(entry)
    assert ID.number_again.format(cancel="batal") not in said[0] and _offered(OTHER) not in said
    await plan.say("ya")
    assert (await _kept(plan), await plan.person.requests()) == (None, 0)


async def test_ya_without_any_number_asks_again_and_saves_no_draft(plan: PlanTalk) -> None:
    await plan.say("kopi 20rb")
    await _says_ya_to_the_price(plan)
    assert await plan.say("ya") == [ASKED]
    await plan.say("batal")
    assert SAVED in (await plan.say("simpan"))[0]  # the draft still waits


async def test_a_late_number_or_ya_makes_nothing_and_is_no_amount(
    plan: PlanTalk, monkeypatch: pytest.MonkeyPatch
) -> None:
    for late in (TYPED, "ya"):
        await _says_ya_to_the_price(plan)
        with monkeypatch.context() as patch:
            patch.setattr(plan_state, "QUESTION_SECONDS", 0)
            assert await plan.say(late) == [ID.too_late]
    assert (await _kept(plan), await plan.person.requests()) == (None, 0)


async def test_a_request_opened_on_the_web_meanwhile_is_named_and_no_number_asked(
    plan: PlanTalk,
) -> None:
    await plan.say("perpanjang 3 bulan")
    await plan.person.signs_up()
    await plan.person.has_contact_number(None)
    assert await plan.say("ya") != [ASKED]
    assert await plan.person.requests() == 1


async def test_a_paused_account_is_told_so_and_no_number_is_kept(plan: PlanTalk) -> None:
    await _says_ya_to_the_price(plan)
    await plan.say(TYPED)
    path = f"/v1/admin/people/{plan.person.payer.user_id}/freeze"
    frozen = await plan.chat.ava.post(path, json={"reason": "cek"}, headers=admin_headers())
    assert frozen.is_success, frozen.text
    said = await plan.say("ya")
    assert not said[0].startswith(MADE)
    assert (await _kept(plan), await plan.person.requests()) == (None, 0)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_question_names_its_way_out_in_each_language(language: Language) -> None:
    lines, cancel = PLAN_SIGN_UP_LINES[language], shown(Word.CANCEL, language)
    yes = shown(Word.YES, language)
    assert f"*{cancel}*" in lines.which_number.format(cancel=cancel)
    assert f"*{cancel}*" in lines.number_again.format(cancel=cancel)
    check = lines.check_number.format(number=OTHER, yes=yes, cancel=cancel)
    assert all(part in check for part in (OTHER, f"*{yes}*", f"*{cancel}*"))
    assert set(lines.number_problems) == set(ID.number_problems)


async def test_no_log_line_holds_the_number(
    plan: PlanTalk, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    await _whatsapp_gives(plan.person, FAKE_CONTACT.removeprefix("+"))
    await _says_ya_to_the_price(plan)
    await plan.say(TYPED)
    await plan.say("ya")
    ours = [r.getMessage() for r in caplog.records if r.name.startswith(("ava", "whatsapp", "bot"))]
    for private in (FAKE_CONTACT, OTHER, OTHER.removeprefix("+"), TYPED):
        assert not any(private in line for line in ours)
    question = SignUpQuestion(SignUpStep.NUMBER, 0, 3, 120_000, "IDR", OTHER)
    assert OTHER not in repr(question)
