"""A connected Google Sheet on Telegram (A6a), as scripted conversations against a fake
Telegram and a fake Google: its link and buttons, a paused sheet, the sheet's language,
Putuskan and Ganti sheet, and one message when it's lost. Connecting is
tests/bot/test_bot_sheet.py's."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from aiogram.methods import AnswerCallbackQuery

from ava.content.sheet_tables import sheet_connections, sheet_updates
from ava.sheet.google import SheetsErrorKind
from ava.sheet.render import render_parts
from ava.sheet.update import Outcome, update_sheet
from bot.people import BotContext
from bot.sheet_lines import EN
from bot.sheet_notices import send_lost_notices

from ..conftest import Databases
from ..support.bot_conversation import Conversation
from ..support.bot_sheet_talk import (
    NEW_SHEET_ID,
    button,
    connected,
    last_markup,
    sheet_talk,
    walk_to_link,
)
from ..support.fake_telegram import last_buttons
from ..support.sheet_api_client import SHEET_ID, link_to, services_like
from ..support.sheet_fakes import EDITOR, FakeSheets


@pytest.fixture
async def sheets() -> FakeSheets:
    return FakeSheets()


@pytest.fixture
async def talk(
    databases: Databases, tmp_path: Path, sheets: FakeSheets
) -> AsyncGenerator[Conversation]:
    async with sheet_talk(databases, tmp_path, sheets) as conversation:
        yield conversation


async def test_a_connected_sheet_shows_its_link_and_buttons(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await connected(talk, sheets)
    await talk.person.say("/sheet")
    shown = talk.seen()[-1]
    buttons = last_buttons(talk.session)
    assert link_to(SHEET_ID) in shown and EN.not_written_yet in shown
    for prefix in ("shref", "shlang", "shrep:ask", "shoff:ask"):
        assert any(data.startswith(prefix) for data in buttons), prefix


async def test_a_connected_sheet_says_it_is_read_only_and_links_the_web_page(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await connected(talk, sheets)
    await talk.person.say("/sheet")
    shown = talk.seen()[-1]
    assert EN.read_only in shown
    assert f"{EN.web_page}\n{BotContext.web_url}/sheet" in shown


async def test_perbarui_sekarang_queues_the_sheet(talk: Conversation, sheets: FakeSheets) -> None:
    await connected(talk, sheets)
    async with talk.databases.owner.begin() as connection:
        await connection.execute(sheet_updates.delete())
    await talk.person.say("/sheet")
    await talk.person.tap(button(talk, "shref"))
    assert await talk.count(sheet_updates) == 1


async def _paused_card(talk: Conversation, sheets: FakeSheets) -> None:
    await connected(talk, sheets)
    async with talk.databases.owner.begin() as connection:
        await connection.execute(sheet_connections.update().values(status="paused"))
    await talk.person.say("/sheet")


async def test_a_paused_sheet_has_coba_lagi_for_refresh_and_an_old_refresh_says_its_paused(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await _paused_card(talk, sheets)
    buttons = last_buttons(talk.session)
    await talk.person.tap("shref")  # from a message shown before it was paused
    answered = [sent for sent in talk.session.sent if isinstance(sent, AnswerCallbackQuery)]
    assert EN.paused in talk.seen()[-1]
    assert not any(data.startswith("shref") for data in buttons)
    assert "shrty" in buttons
    assert (answered[-1].text, answered[-1].show_alert) == (EN.paused, True)


async def test_coba_lagi_on_a_paused_sheet_brings_it_back(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await _paused_card(talk, sheets)
    await talk.person.tap("shrty")
    assert talk.seen()[-1] == EN.back


async def test_coba_lagi_on_a_sheet_google_still_refuses_says_so(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await _paused_card(talk, sheets)
    sheets.fail_on("batch_update", SheetsErrorKind.REJECTED)
    await talk.person.tap("shrty")
    assert talk.seen()[-1] == EN.still_paused


async def test_coba_lagi_on_a_sheet_still_unshared_offers_it_again(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await _paused_card(talk, sheets)
    sheets.sheets[SHEET_ID].shared_as = None
    await talk.person.tap("shrty")
    assert talk.seen()[-1] == EN.lost_not_found
    assert last_markup(talk) is not None  # its own 🔁, not only the older card's


@pytest.mark.usefixtures("japanese_on")
async def test_bahasa_sheet_sets_the_sheets_language(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await connected(talk, sheets)
    await talk.person.say("/sheet")
    await talk.person.tap(button(talk, "shlang"))
    await talk.person.tap("shlang:ja")
    assert talk.seen()[-1] == EN.language_set.format(language="日本語")


async def test_putuskan_asks_first_then_disconnects(talk: Conversation, sheets: FakeSheets) -> None:
    await connected(talk, sheets)
    await talk.person.say("/sheet")
    await talk.person.tap(button(talk, "shoff:ask"))
    asked = talk.seen()[-1]
    assert await talk.count(sheet_connections) == 1  # nothing before the yes
    await talk.person.tap(button(talk, "shoff:yes"))
    assert asked == EN.disconnect_question
    assert talk.seen()[-1] == EN.disconnected
    assert await talk.count(sheet_connections) == 0


async def test_ganti_sheet_connects_a_new_empty_sheet(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await connected(talk, sheets)
    await talk.person.say("/sheet")
    await talk.person.tap(button(talk, "shrep:ask"))
    await talk.person.tap(button(talk, "shrep:yes"))
    code = await walk_to_link(talk)
    sheets.add_sheet(NEW_SHEET_ID, a1=code)
    await talk.person.say(link_to(NEW_SHEET_ID))
    await talk.person.say("/sheet")
    assert link_to(NEW_SHEET_ID) in talk.seen()[-1]
    assert "stopped updating" in str(sheets.sheets[SHEET_ID].batches[-1])


async def test_unsharing_sends_one_message_and_coba_lagi_brings_it_back(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await connected(talk, sheets)
    user_id = await talk.user_id()
    sheets.sheets[SHEET_ID].shared_as = None
    services = services_like(sheets)
    lost = await update_sheet(
        talk.databases.app, services, user_id, datetime.now(UTC), render_parts
    )
    bot = talk.person.bot
    first = await send_lost_notices(bot, talk.client)
    second = await send_lost_notices(bot, talk.client)
    told = talk.seen()[-1]
    sheets.sheets[SHEET_ID].shared_as = EDITOR
    await talk.person.tap(button(talk, "shrty"))
    assert (lost, first, second) == (Outcome.LOST, 1, 0)
    assert told == EN.lost_not_found
    assert talk.seen()[-1] == EN.back
