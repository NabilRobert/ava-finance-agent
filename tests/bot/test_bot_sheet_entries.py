"""The Catatan tabs' switch on Telegram's /sheet (sheet 2.1, section 2), as scripted
conversations against a fake Telegram and a fake Google: on only through its own notice,
Nanti saja changing nothing, a changed notice shown again, off at once, and a refusal said
as it is. What Yosan does with each choice is tests/ava/sheet/test_sheet_entries*.py's."""

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from aiogram.methods import AnswerCallbackQuery
from sqlalchemy import select

from ava.api import sheet_entries as api_sheet_entries
from ava.content.asset_tables import feature_choices
from ava.metadata.vocabulary import Feature
from ava.notices.sheet_entries import NOTICE_VERSION
from ava.rate_limits import HourlyLimit
from bot.replies import lines_for
from bot.sheet_lines import EN
from tests.conftest import Databases
from tests.support.bot_conversation import Conversation
from tests.support.bot_sheet_talk import button, connected, sheet_talk
from tests.support.fake_telegram import last_buttons
from tests.support.sheet_fakes import FakeSheets


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    sheets = FakeSheets()
    async with sheet_talk(databases, tmp_path, sheets) as conversation:
        await connected(conversation, sheets)
        yield conversation


async def _entries_choices(talk: Conversation) -> list[tuple[bool, str]]:
    """Each Catatan choice saved, oldest first: whether on, and the channel it came from."""
    query = (
        select(feature_choices.c.is_on, feature_choices.c.channel)
        .where(feature_choices.c.feature == Feature.GOOGLE_SHEET_ENTRIES)
        .order_by(feature_choices.c.chosen_at)
    )
    async with talk.databases.owner.connect() as connection:
        return [(row.is_on, row.channel) for row in await connection.execute(query)]


async def _switch_assets_off(talk: Conversation) -> None:
    """Assets off behind the bot's back (on the web, say): the sheet can't change now."""
    async with talk.databases.owner.begin() as connection:
        await connection.execute(
            feature_choices.insert().values(
                choice_id=uuid.uuid4(), user_id=await talk.user_id(), feature=Feature.ASSETS,
                is_on=False, notice_version=1, channel="web", chosen_at=datetime.now(UTC),
            )
        )  # fmt: skip


async def _switch_on(talk: Conversation) -> None:
    await talk.person.say("/sheet")
    await talk.person.tap(button(talk, "shcaton:ask"))
    await talk.person.tap(f"shcaton:yes:{NOTICE_VERSION}")


async def test_switching_on_shows_the_notice_first_and_agrees_to_its_version(
    talk: Conversation,
) -> None:
    await talk.person.say("/sheet")
    await talk.person.tap(button(talk, "shcaton:ask"))
    offered = last_buttons(talk.session)
    choices_before_yes = await _entries_choices(talk)
    await talk.person.tap(f"shcaton:yes:{NOTICE_VERSION}")
    assert f"shcaton:yes:{NOTICE_VERSION}" in offered
    assert choices_before_yes == []
    assert talk.seen()[-1] == EN.entries_on
    assert await _entries_choices(talk) == [(True, "bot")]


async def test_nanti_saja_changes_nothing(talk: Conversation) -> None:
    await talk.person.say("/sheet")
    await talk.person.tap(button(talk, "shcaton:ask"))
    await talk.person.tap(button(talk, "shcaton:no"))
    assert talk.seen()[-1] == EN.entries_not_now_reply
    assert await _entries_choices(talk) == []


async def test_a_changed_notice_is_shown_again_instead_of_switching_on(
    talk: Conversation,
) -> None:
    await talk.person.say("/sheet")
    await talk.person.tap(f"shcaton:yes:{NOTICE_VERSION + 1}")  # agreed to a notice not shown
    assert f"shcaton:yes:{NOTICE_VERSION}" in last_buttons(talk.session)
    assert await _entries_choices(talk) == []


async def test_switching_off_is_at_once_and_the_button_offers_on_again(
    talk: Conversation,
) -> None:
    await _switch_on(talk)
    await talk.person.say("/sheet")
    shown_while_on = last_buttons(talk.session)
    await talk.person.tap("shcatoff")
    answered = [sent for sent in talk.session.sent if isinstance(sent, AnswerCallbackQuery)]
    assert "shcatoff" in shown_while_on
    assert answered[-1].text == EN.entries_off
    assert any(data.startswith("shcaton:ask") for data in last_buttons(talk.session))
    assert await _entries_choices(talk) == [(True, "bot"), (False, "bot")]


async def test_an_old_off_button_tapped_again_saves_no_second_choice(
    talk: Conversation,
) -> None:
    await _switch_on(talk)
    await talk.person.say("/sheet")
    await talk.person.tap("shcatoff")
    await talk.person.tap("shcatoff")
    assert await _entries_choices(talk) == [(True, "bot"), (False, "bot")]


async def test_nyalakan_refused_says_why_instead_of_showing_the_notice_again(
    talk: Conversation,
) -> None:
    await talk.person.say("/sheet")
    await talk.person.tap(button(talk, "shcaton:ask"))
    await _switch_assets_off(talk)
    await talk.person.tap(f"shcaton:yes:{NOTICE_VERSION}")
    assert talk.seen()[-1] == EN.assets_first
    assert await _entries_choices(talk) == []


async def test_off_refused_says_why_and_keeps_the_button(talk: Conversation) -> None:
    await _switch_on(talk)
    await talk.person.say("/sheet")
    await _switch_assets_off(talk)
    await talk.person.tap("shcatoff")
    answered = [sent for sent in talk.session.sent if isinstance(sent, AnswerCallbackQuery)]
    assert answered[-1].text == EN.assets_first
    assert "shcatoff" in last_buttons(talk.session)
    assert await _entries_choices(talk) == [(True, "bot")]


async def test_switching_past_the_hourly_limit_says_slow_down(
    talk: Conversation, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api_sheet_entries, "SWITCH_LIMIT", HourlyLimit(1, "catatan switch"))
    await _switch_on(talk)
    await talk.person.say("/sheet")
    await talk.person.tap("shcatoff")
    answered = [sent for sent in talk.session.sent if isinstance(sent, AnswerCallbackQuery)]
    assert answered[-1].text == lines_for(None).slow_down
    assert await _entries_choices(talk) == [(True, "bot")]
