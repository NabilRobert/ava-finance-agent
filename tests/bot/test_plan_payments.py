"""Nothing is paid on Telegram (D140): every way someone could try gets one answer that points
elsewhere, no photo is fetched or kept, and nothing said there holds an amount or a code."""

import re
from collections.abc import AsyncGenerator, Awaitable, Callable
from pathlib import Path
from typing import Literal

import pytest
from aiogram.methods import GetFile

from bot.language import Language
from bot.lines_en import EN as BOT_EN
from bot.plan_lines import PLAN_LINES
from bot.replies import LINES
from bot.telegram_plan_lines import (
    TELEGRAM_PLAN_LINES,
    approved_text,
    pay_elsewhere_text,
    rejected_text,
    undone_text,
)

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.payments import FAKE_NAME, FAKE_NUMBER, FAKE_PROVIDER
from ..support.plan_chats import REASON, PayingPerson, another_code
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import connect_directly

PAY_ELSEWHERE = pay_elsewhere_text("en", has_whatsapp=False)
PAID: dict[Language, str] = {"id": "sudah transfer", "en": "already paid", "ja": "振込済み"}
WITH_CODE: dict[Language, str] = {"id": "PAKET {}", "en": "plan {}", "ja": "プラン {}"}
PLAN_WORD: dict[Language, str] = {"id": "paket", "en": "plan", "ja": "プラン"}
# An amount, a currency, or a code's five digits. A year or a number of questions is neither.
MONEY_OR_CODE = re.compile(r"Rp|IDR|¥|\$|[0-9]{5}|[0-9][.,][0-9]{3}")


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


@pytest.fixture
async def person(talk: Conversation) -> PayingPerson:
    return PayingPerson(talk.databases, await talk.user_id())


def _speaks(talk: Conversation, language: Language) -> None:
    talk.person.user = talk.person.user.model_copy(update={"language_code": language})


def _has_fetched_a_file(talk: Conversation) -> bool:
    return any(isinstance(method, GetFile) for method in talk.session.sent)


@pytest.mark.usefixtures("japanese_on")
@pytest.mark.parametrize("language", ["id", "en", "ja"])
async def test_a_code_is_pointed_elsewhere_and_switches_nothing_on(
    talk: Conversation, person: PayingPerson, language: Language
) -> None:
    code = await person.is_approved()
    _speaks(talk, language)
    elsewhere = pay_elsewhere_text(language, has_whatsapp=False)
    await talk.person.say(WITH_CODE[language].format(code))
    meant_spending = TELEGRAM_PLAN_LINES[language].meant_spending
    assert talk.seen()[-1] == f"{elsewhere}\n{meant_spending}"
    await talk.person.say(code)
    assert talk.seen()[-1] == elsewhere
    assert (await person.state(), await person.kept_texts()) == ("approved", 0)


@pytest.mark.usefixtures("japanese_on")
@pytest.mark.parametrize("language", ["id", "en", "ja"])
async def test_saying_it_was_paid_is_pointed_elsewhere_and_the_photo_isnt_kept(
    talk: Conversation, person: PayingPerson, language: Language
) -> None:
    await person.signs_up()
    _speaks(talk, language)
    before = len(talk.seen())
    await talk.person.say(PAID[language])
    await talk.person.send_photo(PAID[language])
    assert talk.seen()[before:] == [pay_elsewhere_text(language, has_whatsapp=False)] * 2
    assert (await person.proofs(), await person.kept_texts()) == (0, 0)
    assert not _has_fetched_a_file(talk)


async def test_whatsapp_is_named_only_to_an_account_connected_to_one(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    await talk.person.say("sudah transfer")
    assert "WhatsApp" not in talk.seen()[-1]
    await connect_directly(talk.databases.app, person.payer.user_id, new_lid())
    await talk.person.say("sudah transfer")
    assert talk.seen()[-1] == pay_elsewhere_text("en", has_whatsapp=True)


@pytest.mark.parametrize("caption", [None, "lunas"])
async def test_a_photo_is_never_asked_about(
    talk: Conversation, person: PayingPerson, caption: str | None
) -> None:
    await person.signs_up()
    await talk.person.send_photo(caption)
    assert talk.seen()[-1] == BOT_EN.photo_needs_caption
    await talk.person.send_photo("sudah bayar listrik 200rb")
    assert last_buttons(talk.session)[0].startswith("save:")


async def test_with_no_request_open_a_photo_is_as_before(talk: Conversation) -> None:
    await talk.person.send_photo("sudah transfer")
    assert talk.seen()[-1] == BOT_EN.photo_needs_caption


async def test_a_file_is_met_with_silence(talk: Conversation, person: PayingPerson) -> None:
    await person.signs_up()
    before = len(talk.seen())
    await talk.person.send_file("application/pdf", "sudah transfer")
    assert (len(talk.seen()), _has_fetched_a_file(talk)) == (before, False)


async def test_a_code_is_never_the_name_an_amount_waits_for(
    talk: Conversation, person: PayingPerson
) -> None:
    code = await person.is_approved()
    await talk.person.say("25rb")
    await talk.person.say(f"PAKET {code}")
    assert talk.seen()[-1].startswith(PAY_ELSEWHERE)


async def test_another_number_stays_an_amount_while_a_code_waits(
    talk: Conversation, person: PayingPerson
) -> None:
    number = another_code(await person.is_approved())
    await talk.person.say(number)
    assert talk.seen()[-1].startswith(f"{number} for what?")


@pytest.mark.parametrize("text", ["paket 15000", "beli paket 12981"])
async def test_a_parcels_price_stays_an_entry_while_a_code_waits(
    talk: Conversation, person: PayingPerson, text: str
) -> None:
    await person.is_approved()
    await talk.person.say(text)
    assert last_buttons(talk.session)[0].startswith("save:")


async def test_while_plans_are_off_the_same_words_are_an_entry(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        await conversation.person.say("PAKET 12345")
        assert last_buttons(conversation.session)[0].startswith("save:")


async def test_someone_not_let_in_is_answered_once(databases: Databases, tmp_path: Path) -> None:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        await conversation.person.say("/start")
        before = len(conversation.seen())
        await conversation.person.say("12345")
        assert len(conversation.seen()) == before + 1


@pytest.mark.usefixtures("japanese_on")
@pytest.mark.parametrize("language", ["id", "en", "ja"])
@pytest.mark.parametrize(
    ("reaches", "line"),
    [
        (PayingPerson.signs_up, "to_pay"),
        (PayingPerson.is_rejected, "rejected"),
        (PayingPerson.is_approved, "approved"),
    ],
)
async def test_paket_says_the_next_step_with_no_amount_code_or_bank_detail(
    talk: Conversation,
    person: PayingPerson,
    language: Language,
    reaches: Callable[[PayingPerson], Awaitable[object]],
    line: Literal["to_pay", "rejected", "approved"],
) -> None:
    await reaches(person)
    _speaks(talk, language)
    before = len(talk.seen())
    await talk.person.say(PLAN_WORD[language])
    said = "\n".join(talk.seen()[before:])
    lines = TELEGRAM_PLAN_LINES[language]
    expected = {"to_pay": lines.to_pay, "rejected": lines.rejected, "approved": lines.approved}
    assert expected[line].format(months=1, web="/web") in said
    assert MONEY_OR_CODE.search(said) is None
    for private in (REASON, FAKE_NUMBER, FAKE_NAME, FAKE_PROVIDER):
        assert private not in said


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_no_answer_about_a_payment_holds_an_amount_or_a_code(language: Language) -> None:
    lines = TELEGRAM_PLAN_LINES[language]
    said = [
        pay_elsewhere_text(language, has_whatsapp=True),
        approved_text(language, "2027-04-10", "2027-05-09"),
        rejected_text(language, "2027-04-10"),
        undone_text(language, "2027-04-10"),
        lines.meant_spending,
        PLAN_LINES[language].checking,
    ]
    assert MONEY_OR_CODE.search("\n".join(said)) is None


def test_an_approval_says_the_plan_runs_without_the_button_and_until_when() -> None:
    assert approved_text("en", "2027-04-10", "2027-05-09").endswith(
        "\n\nEven if you don't press it, your plan runs by itself from 10 April 2027 to 9 May 2027."
    )


@pytest.mark.usefixtures("japanese_on")
@pytest.mark.parametrize("language", ["id", "en", "ja"])
async def test_the_delete_question_says_a_payment_stays_only_to_someone_who_paid(
    talk: Conversation, person: PayingPerson, language: Language
) -> None:
    _speaks(talk, language)
    stays = LINES[language].delete_keeps_payments
    await person.signs_up()
    await talk.person.say("/delete")
    before = talk.seen()[-1]
    await person.is_approved_after(await person.newest())
    await talk.person.say("/delete")
    after = talk.seen()[-1]
    assert (stays in before, after) == (False, f"{before}\n{stays}")
