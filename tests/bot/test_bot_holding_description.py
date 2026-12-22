"""A holding draft's ✏️ Keterangan on Telegram (slice A6a), as scripted conversations: the
next message is the description, the card shows it and ✅ saves it; too long is asked for
again; a card number gets the sensitive answer and the bot keeps waiting; with assets
switched off meanwhile, the bot says so."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.content.asset_tables import holdings
from ava.content.tables import ledger_entries
from ava.fields import MAX_HOLDING_DESCRIPTION_CHARS
from bot.asset_lines import EN
from bot.lines_en import EN as LINES_EN
from tests.conftest import Databases
from tests.support.bot_conversation import Conversation, talk_to_bot
from tests.support.fake_telegram import last_buttons

TELEGRAM_BUTTON_BYTES = 64
SAVINGS = "tabungan di BCA, untuk dana darurat"


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as conversation:
        await conversation.agree_and_set_up()
        await conversation.person.say("/aset")
        await conversation.person.tap(_button(conversation, "aon:1:"))  # switch assets on
        await conversation.person.say("tabungan 5jt")
        await conversation.person.tap(_button(conversation, "hdesc:"))  # ✏️
        yield conversation


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def _descriptions(talk: Conversation) -> list[str | None]:
    async with talk.databases.owner.connect() as connection:
        return list((await connection.scalars(select(holdings.c.description))).all())


async def test_pencil_asks_for_the_description(talk: Conversation) -> None:
    assert talk.seen()[-1] == EN.ask_description


async def test_the_next_message_shows_on_the_card_and_the_tick_saves_it(
    talk: Conversation,
) -> None:
    await talk.person.say(SAVINGS)
    card = talk.seen()[-1]
    await talk.person.tap(_button(talk, "hsave:"))
    assert EN.save_question in card and SAVINGS in card
    assert await _descriptions(talk) == [SAVINGS]


async def test_a_description_past_the_limit_is_asked_for_again(talk: Conversation) -> None:
    await talk.person.say("x" * (MAX_HOLDING_DESCRIPTION_CHARS + 1))
    refused = talk.seen()[-1]
    await talk.person.say(SAVINGS)
    assert refused == EN.bad_description.format(limit=MAX_HOLDING_DESCRIPTION_CHARS)
    assert SAVINGS in talk.seen()[-1]


async def test_a_card_number_gets_the_answer_a_name_with_one_gets(talk: Conversation) -> None:
    await talk.person.say("kartu 4111 1111 1111 1111")
    assert talk.seen()[-1] == LINES_EN.sensitive


async def test_after_a_card_number_the_retyped_text_is_the_description_not_an_entry(
    talk: Conversation,
) -> None:
    await talk.person.say("kartu 4111 1111 1111 1111")
    await talk.person.say("kopi 35rb")
    assert "kopi 35rb" in talk.seen()[-1]
    assert await talk.count(ledger_entries) == 0


async def test_every_card_button_fits_telegrams_limit(talk: Conversation) -> None:
    await talk.person.say(SAVINGS)
    buttons = last_buttons(talk.session)
    assert max(len(data.encode()) for data in buttons) <= TELEGRAM_BUTTON_BYTES


async def test_a_description_after_assets_are_switched_off_says_they_are_off(
    talk: Conversation,
) -> None:
    describe = _button(talk, "hdesc:")  # ✏️ on the card, as the fixture tapped it
    await talk.person.say("/aset")
    await talk.person.tap(_button(talk, "hoff:"))  # switch off ...
    await talk.person.tap(_button(talk, "hoff:keep"))  # ... keeping the holdings
    await talk.person.tap(describe)
    await talk.person.say(SAVINGS)
    assert talk.seen()[-1] == EN.assets_off
