"""Talking to the bot about the Google Sheet in tests (A6a): agreeing, walking the connect
steps to the link, and a sheet connected, shared by tests/bot/test_bot_sheet.py (connecting)
and tests/bot/test_bot_sheet_manage.py (a connected sheet's buttons and losses)."""

import re
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram.types import InlineKeyboardMarkup

from bot.sheet_lines import EN
from tests.conftest import Databases
from tests.support.bot_conversation import Conversation, talk_to_bot
from tests.support.fake_telegram import last_buttons
from tests.support.sheet_api_client import SHEET_ID, link_to
from tests.support.sheet_fakes import FakeSheets

CODE_LINE = re.compile(r"\n([2-9A-Z]{6})\n")
NEW_SHEET_ID = "1ANewEmptySheet_abcdefghijklmnopqrstuvwxyz0"


@asynccontextmanager
async def sheet_talk(
    databases: Databases, tmp_path: Path, sheets: FakeSheets
) -> AsyncGenerator[Conversation]:
    """An approved person talking to a bot whose assets are open, Google faked by `sheets`."""
    async with talk_to_bot(databases, tmp_path, assets_open=True, sheets=sheets) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


def button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


def last_markup(talk: Conversation) -> InlineKeyboardMarkup | None:
    return getattr(talk.session.sent[-1], "reply_markup", None)


async def agree(talk: Conversation) -> None:
    """Assets on, the sheet notice agreed: the walkthrough's intro is shown."""
    await talk.person.say("/aset")
    await talk.person.tap(button(talk, "aon:1:"))
    await talk.person.say("/sheet")
    await talk.person.tap(button(talk, "shon:1:"))


async def walk_to_link(talk: Conversation) -> str:
    """Mulai, then ✅ on steps 1 to 3: step 4 waits for the link. Returns the A1 code."""
    for step in (1, 2, 3):
        await talk.person.tap(f"shwalk:{step}")
    code = code_in(talk.seen()[-1])
    await talk.person.tap("shwalk:4")
    return code


def code_in(text: str) -> str:
    found = CODE_LINE.search(text)
    assert found is not None, text
    return found[1]


async def connected(talk: Conversation, sheets: FakeSheets) -> None:
    await agree(talk)
    code = await walk_to_link(talk)
    sheets.add_sheet(SHEET_ID, a1=code)
    await talk.person.say(link_to(SHEET_ID))
    assert talk.seen()[-1] == EN.connected
