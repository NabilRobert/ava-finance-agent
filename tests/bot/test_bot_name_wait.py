"""On Telegram, a bare amount asks what it was for (D112), and the help word typed alone is
/help, as the fixed replies to small talk say."""

import html
import itertools
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from aiogram.methods import SendMessage

from ava.content.tables import attachments, entry_drafts
from ava.parsing.typed_words import HELP_WORDS
from ava.request.request_fields import MAX_MESSAGE_CHARS
from bot import layout, replies
from bot.lines_en import EN

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def test_a_bare_amount_asks_its_name_with_an_example_built_from_it(
    talk: Conversation,
) -> None:
    await talk.person.say("25rb")
    asked = talk.session.sent[-1]
    assert isinstance(asked, SendMessage) and asked.parse_mode == "HTML"  # the <b> is bold
    assert asked.text == (
        "25rb for what? Reply with its name, for example <b>coffee</b>. Next time you can "
        "write it in one go: <b>coffee 25rb</b>"
    )


async def test_the_name_brings_back_the_usual_draft(talk: Conversation) -> None:
    await talk.person.say("25rb")
    await talk.person.say("kopi")
    assert last_buttons(talk.session)[0].startswith("save:")
    assert "kopi" in talk.seen()[-1]


async def test_batal_ends_the_wait_and_keeps_nothing(talk: Conversation) -> None:
    await talk.person.say("25rb")
    await talk.person.say("batal")
    assert talk.seen()[-1] == EN.name_wait_cancelled
    assert await talk.count(entry_drafts) == 0


async def test_the_help_word_typed_alone_shows_help(talk: Conversation) -> None:
    await talk.person.say("bantuan")
    help_text = layout.help_message(EN).as_kwargs()["text"]
    assert talk.seen()[-1] == help_text


async def test_a_photo_captioned_with_only_an_amount_asks_its_name_quoting_the_caption(
    talk: Conversation,
) -> None:
    await talk.person.send_photo(caption="25rb")
    assert talk.seen()[-1].startswith("25rb for what?")


async def test_a_photo_captioned_with_only_an_amount_is_attached_once_named_and_saved(
    talk: Conversation,
) -> None:
    await talk.person.send_photo(caption="25rb")
    await talk.person.say("kopi")
    await talk.person.tap(last_buttons(talk.session)[0])  # ✅
    assert await talk.count(attachments) == 1


async def test_a_waiting_photo_outlasts_small_talk_answered_during_the_wait(
    talk: Conversation,
) -> None:
    await talk.person.send_photo(caption="25rb")
    await talk.person.say("halo")  # answered as itself; the amount still waits
    await talk.person.say("kopi")
    await talk.person.tap(last_buttons(talk.session)[0])  # ✅
    assert await talk.count(attachments) == 1


async def test_a_waiting_photo_is_not_attached_to_a_later_entry_with_its_own_amount(
    talk: Conversation,
) -> None:
    await talk.person.send_photo(caption="25rb")
    await talk.person.say("bakso 30rb")  # ends the wait: a new entry, not the 25rb named
    await talk.person.tap(last_buttons(talk.session)[0])  # ✅
    assert await talk.count(attachments) == 0


async def test_a_very_long_bare_amount_still_gets_its_question_in_one_message(
    talk: Conversation,
) -> None:
    await talk.person.say("25rb " + "&" * 900)
    asked = talk.session.sent[-1]
    assert isinstance(asked, SendMessage) and asked.text is not None
    assert len(asked.text) < MAX_MESSAGE_CHARS
    assert " for what? " in asked.text


def test_a_shortened_amount_is_cut_before_it_is_escaped() -> None:
    asked = replies.name_question("25rb " + "&" * 900, EN, str, html.escape)
    amount = asked.split(" for what?")[0]
    assert amount.endswith("&amp;…")  # whole escapes only, never a cut "&am"


ALL_HELP_WORDS = list(itertools.chain.from_iterable(HELP_WORDS.values()))


@pytest.mark.parametrize("word", ALL_HELP_WORDS)
async def test_every_shared_help_word_typed_alone_shows_help(talk: Conversation, word: str) -> None:
    await talk.person.say(word)
    assert talk.seen()[-1] == layout.help_message(EN).as_kwargs()["text"]


async def test_the_help_word_is_read_as_whatsapp_reads_it(talk: Conversation) -> None:
    # A full-width letter, upper case and a final "!": all read away, as on WhatsApp.
    await talk.person.say("\N{FULLWIDTH LATIN CAPITAL LETTER B}ANTUAN!")
    assert talk.seen()[-1] == layout.help_message(EN).as_kwargs()["text"]


async def test_a_waiting_photo_never_goes_to_an_amount_that_replaced_its_wait(
    talk: Conversation,
) -> None:
    await talk.person.send_photo(caption="25rb")
    await talk.client.draft(str(await talk.user_id()), "50rb", "web")  # a new wait, elsewhere
    await talk.person.say("bensin")  # names the 50rb
    await talk.person.tap(last_buttons(talk.session)[0])  # ✅
    assert await talk.count(attachments) == 0
