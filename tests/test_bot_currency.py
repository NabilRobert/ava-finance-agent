"""Yen in the bot (D39): the newcomer question, yen drafts, and the yen amount correction."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import select, update

from ava.agreement import CURRENT_VERSION
from ava.content.tables import ledger_entries, users
from ava.parsing.amount import Currency
from bot import layout, replies
from bot.cell import two_sides
from bot.lines_en import EN
from tests.conftest import Databases
from tests.fake_telegram import last_buttons
from tests.test_bot import Conversation, talk_to_bot


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        yield conversation


async def _accepted(talk: Conversation) -> None:
    await talk.person.say("/start")
    await talk.person.tap(last_buttons(talk.session)[0])  # "I agree"


async def _approved(talk: Conversation) -> None:
    await _accepted(talk)
    await talk.approve()


async def _home(talk: Conversation) -> str:
    async with talk.databases.owner.connect() as connection:
        return await connection.scalar(select(users.c.home_currency)) or ""


async def _set_home(talk: Conversation, home: Currency) -> None:
    async with talk.databases.owner.begin() as connection:
        await connection.execute(update(users).values(home_currency=home))


async def _approved_at_home_in(talk: Conversation, home: Currency) -> None:
    await _approved(talk)
    await _set_home(talk, home)


async def test_a_newcomer_is_offered_rupiah_or_yen_after_accepting(talk: Conversation) -> None:
    await _accepted(talk)
    assert last_buttons(talk.session) == ["home:IDR", "home:JPY"]


async def test_choosing_yen_sets_the_home_currency_and_says_so(talk: Conversation) -> None:
    await _accepted(talk)
    await talk.person.tap("home:JPY")
    assert (await _home(talk), talk.seen()[-1]) == ("JPY", EN.home_currency_chosen_yen)


async def test_someone_already_in_ava_is_not_asked_again(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.tap(f"terms:yes:{CURRENT_VERSION}")  # the Accept button, tapped again
    assert talk.seen().count(EN.home_currency_question) == 1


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
    expected = "Already saved\n" + two_sides("ramen", "¥1,200")[0]  # the amount on the box's edge
    assert layout.gone_card(gone, EN).as_kwargs()["text"] == expected
