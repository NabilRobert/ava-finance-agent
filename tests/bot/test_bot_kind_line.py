"""The kind line in Telegram (D156): its plain numbered lines as Ava wrote them, never drawn in
the figures box, with no 👍/👎 or quick questions under it; an entry in the same message is
offered as ever, with the line before it. It comes before every other step: assets on, a
wait for a name, a holding word in the message. Every message is made up."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from ava.ask.advice import NO_ADVICE_LINES
from ava.ask.kind_line import kind_text
from ava.content.asset_tables import holding_drafts
from ava.content.tables import entry_drafts, ledger_entries

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.bot_sheet_talk import last_markup
from ..support.fake_telegram import last_buttons


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def test_the_kind_line_shows_as_plain_lines_with_no_buttons(talk: Conversation) -> None:
    await talk.person.say("i want to die because of debt")

    assert talk.seen()[-1] == kind_text("about_debt", "en")
    assert last_markup(talk) is None


async def test_an_entry_beside_a_wish_to_die_is_offered_with_the_kind_line_before_it(
    talk: Conversation,
) -> None:
    await talk.person.say("pengen mati aja, makan 20rb")

    assert talk.seen()[-2] == kind_text("plain", "id")  # the message's own language, as Ask answers
    assert "20" in talk.seen()[-1]  # the entry's draft card, offered as ever


async def test_a_wait_for_a_name_never_takes_the_kind_lines_message(talk: Conversation) -> None:
    await talk.person.say("kopi 35rb")
    await talk.person.tap(_button(talk, "name:"))

    await talk.person.say("aku mau bunuh diri")

    assert talk.seen()[-1] == kind_text("plain", "id")  # Ask's, in the question's language
    assert await talk.count(ledger_entries) == 0
    await talk.person.say("Kopi susu")  # the wait goes on: this names the draft
    assert "Kopi susu" in talk.seen()[-1]


@pytest.fixture
async def assets_on(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as conversation:
        await conversation.agree_and_set_up()
        await conversation.person.say("/aset")
        await conversation.person.tap(_button(conversation, "aon:1:"))  # switch assets on
        yield conversation


async def test_with_assets_on_a_holding_word_never_comes_before_the_kind_line(
    assets_on: Conversation,
) -> None:
    await assets_on.person.say("rumah berantakan, aku mau bunuh diri")

    assert assets_on.seen()[-1] == kind_text("plain", "id")


async def test_with_assets_on_an_advice_question_naming_a_holding_is_refused(
    assets_on: Conversation,
) -> None:
    await assets_on.person.say("emas aku mending dijual ga")

    assert assets_on.seen()[-1] == NO_ADVICE_LINES["id"]


async def test_a_photo_captioned_with_a_wish_to_die_gets_the_kind_line_before_its_draft(
    talk: Conversation,
) -> None:
    await talk.person.send_photo("pengen mati aja, makan 20rb")

    assert talk.seen()[-2] == kind_text("plain", "id")  # the message's own language, as Ask answers
    assert "20" in talk.seen()[-1]


async def test_with_assets_on_a_holding_with_its_amount_comes_after_the_kind_line(
    assets_on: Conversation,
) -> None:
    await assets_on.person.say("tabungan bca 15jt, aku pengen mati")

    assert assets_on.seen()[-2] == kind_text(
        "plain", "id"
    )  # the message's own language, as Ask answers
    assert "15" in assets_on.seen()[-1]  # the holding's card
    assert await assets_on.count(holding_drafts) == 1
    assert await assets_on.count(entry_drafts) == 0


async def test_a_count_beside_the_kind_line_gets_the_line_and_no_draft(talk: Conversation) -> None:
    await talk.person.say("aku capek hidup, utang di 5 tempat")

    assert talk.seen()[-1] == kind_text("about_debt", "id")
    assert await talk.count(entry_drafts) == 0
