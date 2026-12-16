"""The Google Sheet on Telegram (A6a), as scripted conversations against a fake Telegram and a
fake Google: `/sheet` in each state, connecting with every refusal, the buttons on a connected
sheet, and one message when a sheet is lost."""

import re
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ava.content.sheet_tables import sheet_connections, sheet_updates
from ava.sheet.render import render_update
from ava.sheet.update import Outcome, update_sheet
from bot.sheet_lines import EN
from bot.sheet_notices import send_lost_notices
from tests.bot_conversation import Conversation, talk_to_bot
from tests.conftest import Databases
from tests.fake_telegram import last_buttons
from tests.sheet_api_client import SHEET_ID, link_to, services_like
from tests.sheet_fakes import EDITOR, SERVICE_ACCOUNT, VIEWER, FakeSheets

CODE_LINE = re.compile(r"\n([2-9A-Z]{6})\n")
NEW_SHEET_ID = "1ANewEmptySheet_abcdefghijklmnopqrstuvwxyz0"


@pytest.fixture
async def sheets() -> FakeSheets:
    return FakeSheets()


@pytest.fixture
async def talk(
    databases: Databases, tmp_path: Path, sheets: FakeSheets
) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, assets_open=True, sheets=sheets) as conversation:
        await conversation.agree_and_approve()
        yield conversation


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def _agree(talk: Conversation) -> str:
    """Assets on, the sheet notice agreed: the steps are shown. Returns the A1 code."""
    await talk.person.say("/aset")
    await talk.person.tap(_button(talk, "aon:1:"))
    await talk.person.say("/sheet")
    await talk.person.tap(_button(talk, "shon:1:"))
    return _code_in(talk.seen()[-1])


def _code_in(text: str) -> str:
    found = CODE_LINE.search(text)
    assert found is not None, text
    return found[1]


async def _connected(talk: Conversation, sheets: FakeSheets) -> None:
    code = await _agree(talk)
    sheets.add_sheet(SHEET_ID, a1=code)
    await talk.person.say(link_to(SHEET_ID))
    assert talk.seen()[-1] == EN.connected


async def test_sheet_with_assets_off_says_to_switch_them_on_first(talk: Conversation) -> None:
    await talk.person.say("/sheet")
    assert talk.seen()[-1] == EN.assets_first


async def test_agreeing_shows_the_steps_with_yosans_address_and_a_code(talk: Conversation) -> None:
    await talk.person.say("/aset")
    await talk.person.tap(_button(talk, "aon:1:"))
    await talk.person.say("/sheet")
    notice = talk.seen()[-1]
    await talk.person.tap(_button(talk, "shon:1:"))
    steps = talk.seen()[-1]
    assert "Google" in notice
    assert SERVICE_ACCOUNT in steps and EN.steps_title in steps
    assert len(_code_in(steps)) == 6


async def test_not_shared_then_shared_and_coba_lagi_connects(
    talk: Conversation, sheets: FakeSheets
) -> None:
    code = await _agree(talk)
    await talk.person.say(link_to(SHEET_ID))  # not shared with Yosan yet
    refused = talk.seen()[-1]
    sheets.add_sheet(SHEET_ID, a1=code)  # the person shares it and types the code
    await talk.person.tap(_button(talk, "shchk"))
    assert refused == EN.problems["cant_open"].format(address=SERVICE_ACCOUNT)
    assert talk.seen()[-1] == EN.connected
    assert await talk.count(sheet_connections) == 1


@dataclass(frozen=True)
class Shared:
    """A sheet as the person shared it."""

    has_code: bool = True
    tab_titles: tuple[str, ...] = ("Sheet1",)
    shared_as: str = EDITOR


@pytest.mark.parametrize(
    ("shared", "problem"),
    [
        (Shared(has_code=False), "wrong_code"),
        (Shared(tab_titles=("Sheet1", "Budget")), "not_empty"),
        (Shared(shared_as=VIEWER), "viewer_only"),
    ],
)
async def test_each_refusal_says_what_to_do(
    talk: Conversation, sheets: FakeSheets, shared: Shared, problem: str
) -> None:
    code = await _agree(talk)
    a1 = code if shared.has_code else "NOPE22"
    sheets.add_sheet(SHEET_ID, a1=a1, tab_titles=shared.tab_titles, shared_as=shared.shared_as)
    await talk.person.say(link_to(SHEET_ID))
    expected = EN.problems[problem].format(address=SERVICE_ACCOUNT, code=code)
    assert talk.seen()[-1] == expected
    assert await talk.count(sheet_connections) == 0


async def test_a_link_that_isnt_a_sheet_is_refused(talk: Conversation) -> None:
    await _agree(talk)
    await talk.person.say("https://example.com/my-sheet")
    assert talk.seen()[-1] == EN.problems["not_a_sheets_link"]


async def test_the_eleventh_check_in_an_hour_is_refused(talk: Conversation) -> None:
    await _agree(talk)
    for _ in range(10):
        await talk.person.say(link_to(SHEET_ID))
    await talk.person.say(link_to(SHEET_ID))
    assert talk.seen()[-1] == EN.problems["too_many_tries"]
    assert getattr(talk.session.sent[-1], "reply_markup", None) is None  # no 🔁: only waiting helps


async def test_an_everyday_message_while_waiting_is_still_an_entry(talk: Conversation) -> None:
    await _agree(talk)
    await talk.person.say("kopi 35rb")
    assert any(data.startswith("save:") for data in last_buttons(talk.session))


async def test_a_connected_sheet_shows_its_link_and_buttons(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await _connected(talk, sheets)
    await talk.person.say("/sheet")
    shown = talk.seen()[-1]
    buttons = last_buttons(talk.session)
    assert link_to(SHEET_ID) in shown and EN.not_written_yet in shown
    for prefix in ("shref", "shlang", "shrep:ask", "shoff:ask"):
        assert any(data.startswith(prefix) for data in buttons), prefix


async def test_perbarui_sekarang_queues_the_sheet(talk: Conversation, sheets: FakeSheets) -> None:
    await _connected(talk, sheets)
    async with talk.databases.owner.begin() as connection:
        await connection.execute(sheet_updates.delete())
    await talk.person.say("/sheet")
    await talk.person.tap(_button(talk, "shref"))
    assert await talk.count(sheet_updates) == 1


async def test_bahasa_sheet_sets_the_sheets_language(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await _connected(talk, sheets)
    await talk.person.say("/sheet")
    await talk.person.tap(_button(talk, "shlang"))
    await talk.person.tap("shlang:ja")
    assert talk.seen()[-1] == EN.language_set.format(language="日本語")


async def test_putuskan_asks_first_then_disconnects(talk: Conversation, sheets: FakeSheets) -> None:
    await _connected(talk, sheets)
    await talk.person.say("/sheet")
    await talk.person.tap(_button(talk, "shoff:ask"))
    asked = talk.seen()[-1]
    assert await talk.count(sheet_connections) == 1  # nothing before the yes
    await talk.person.tap(_button(talk, "shoff:yes"))
    assert asked == EN.disconnect_question
    assert talk.seen()[-1] == EN.disconnected
    assert await talk.count(sheet_connections) == 0


async def test_ganti_sheet_connects_a_new_empty_sheet(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await _connected(talk, sheets)
    await talk.person.say("/sheet")
    await talk.person.tap(_button(talk, "shrep:ask"))
    await talk.person.tap(_button(talk, "shrep:yes"))
    code = _code_in(talk.seen()[-1])
    sheets.add_sheet(NEW_SHEET_ID, a1=code)
    await talk.person.say(link_to(NEW_SHEET_ID))
    await talk.person.say("/sheet")
    assert link_to(NEW_SHEET_ID) in talk.seen()[-1]
    assert "stopped updating" in str(sheets.sheets[SHEET_ID].batches[-1])


async def test_unsharing_sends_one_message_and_coba_lagi_brings_it_back(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await _connected(talk, sheets)
    user_id = await talk.user_id()
    sheets.sheets[SHEET_ID].shared_as = None
    services = services_like(sheets)
    lost = await update_sheet(
        talk.databases.app, services, user_id, datetime.now(UTC), render_update
    )
    bot = talk.person.bot
    first = await send_lost_notices(bot, talk.client)
    second = await send_lost_notices(bot, talk.client)
    told = talk.seen()[-1]
    sheets.sheets[SHEET_ID].shared_as = EDITOR
    await talk.person.tap(_button(talk, "shrty"))
    assert (lost, first, second) == (Outcome.LOST, 1, 0)
    assert told == EN.lost_not_found
    assert talk.seen()[-1] == EN.back


async def test_sheet_says_nothing_until_assets_open(databases: Databases, tmp_path: Path) -> None:
    async with talk_to_bot(databases, tmp_path, sheets=FakeSheets()) as closed:
        await closed.agree_and_approve()
        before = len(closed.seen())
        await closed.person.say("/sheet")
        assert len(closed.seen()) == before


async def test_without_a_google_key_sheet_says_it_isnt_available(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as no_key:
        await no_key.agree_and_approve()
        await no_key.person.say("/sheet")
        assert no_key.seen()[-1] == EN.unavailable
