"""Yen in the bot (D39): yen drafts and the yen amount correction. Choosing the home
currency is in the first setup (test_bot_setup.py)."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import select, update

from ava.content.tables import ledger_entries, users
from ava.parsing.amount import Currency
from bot import layout, replies
from bot.frozen import InChat
from bot.lines_en import EN

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        yield conversation


async def _accepted(talk: Conversation) -> None:
    await talk.person.say("/start")
    await talk.person.tap(last_buttons(talk.session)[0])  # "I agree"


async def _approved(talk: Conversation) -> None:
    await _accepted(talk)
    await talk.set_up()


async def _set_home(talk: Conversation, home: Currency) -> None:
    async with talk.databases.owner.begin() as connection:
        await connection.execute(update(users).values(home_currency=home))


async def _approved_at_home_in(talk: Conversation, home: Currency) -> None:
    await _approved(talk)
    await _set_home(talk, home)


async def test_a_yen_draft_shows_its_amount_in_yen(talk: Conversation) -> None:
    await _approved_at_home_in(talk, Currency.JPY)
    await talk.person.say("ramen 1200")
    assert "¥1,200" in talk.seen()[-1]


async def test_implied_rupiah_says_how_it_was_read_for_a_yen_home(talk: Conversation) -> None:
    await _approved_at_home_in(talk, Currency.JPY)
    await talk.person.say("makan 25rb")
    assert "Rp25.000" in talk.seen()[-1]
    assert EN.implied_rupiah in talk.seen()[-1]


async def test_a_rupiah_draft_carries_no_currency_note(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("makan 25rb")
    assert EN.implied_rupiah not in talk.seen()[-1]


async def test_the_amount_correction_on_a_yen_draft_reads_yen(talk: Conversation) -> None:
    await _approved_at_home_in(talk, Currency.JPY)
    await talk.person.say("ramen 1200")
    edit = next(data for data in last_buttons(talk.session) if data.startswith("edit:"))
    assert edit.endswith(":JPY")
    await talk.person.tap(edit)
    await talk.person.say("500")
    assert "¥500" in talk.seen()[-1]  # the draft again, to confirm
    await talk.person.tap(last_buttons(talk.session)[0])  # ✅
    async with talk.databases.owner.connect() as connection:
        saved = (
            await connection.execute(
                select(ledger_entries.c.amount_minor, ledger_entries.c.currency)
            )
        ).one()
    assert tuple(saved) == (500, "JPY")
    assert "¥500" in talk.seen()[-1]  # the "Saved" reply


async def test_a_yen_mark_on_no_amount_is_explained(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("makan¥1200")
    assert talk.seen()[-1] == EN.unclear_currency


def test_money_writes_yen_with_a_yen_sign_and_commas() -> None:
    assert replies.money(1_200_000, "JPY") == "¥1,200,000"


def test_money_writes_rupiah_with_dots_as_before() -> None:
    assert replies.money(35_000) == "Rp35.000"


def test_a_gone_draft_says_its_saved_yen_amount_in_yen() -> None:
    gone = {
        "outcome": "saved",
        "entry": {"transaction_name": "ramen", "amount_minor": 1200, "currency": "JPY"},
    }
    row = layout.gone_card(gone, EN, InChat("en", "telegram")).as_kwargs()["text"].split("\n")[1]
    assert row.startswith("ramen") and row.endswith("¥1,200")
