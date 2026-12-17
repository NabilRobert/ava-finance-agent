"""The Google Sheet on Telegram (A6a), as scripted conversations against a fake Telegram and a
fake Google: `/sheet` in each state, the connect walkthrough one step at a time with every
refusal sending the person back to the step that fixes it, the buttons on a connected sheet,
and one message when a sheet is lost."""

import re
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from aiogram.methods import AnswerCallbackQuery, SendMessage
from aiogram.types import InlineKeyboardMarkup

from ava.content.sheet_tables import sheet_connections, sheet_link_codes, sheet_updates
from ava.sheet.render import render_update
from ava.sheet.update import Outcome, update_sheet
from bot.sheet_cards import is_google_down
from bot.sheet_lines import EN
from bot.sheet_notices import send_lost_notices
from bot.sheet_walk_lines import EN as WALK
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


def _last_markup(talk: Conversation) -> InlineKeyboardMarkup | None:
    return getattr(talk.session.sent[-1], "reply_markup", None)


async def _agree(talk: Conversation) -> None:
    """Assets on, the sheet notice agreed: the walkthrough's intro is shown."""
    await talk.person.say("/aset")
    await talk.person.tap(_button(talk, "aon:1:"))
    await talk.person.say("/sheet")
    await talk.person.tap(_button(talk, "shon:1:"))


async def _walk_to_link(talk: Conversation) -> str:
    """Mulai, then ✅ on steps 1 to 3: step 4 waits for the link. Returns the A1 code."""
    for step in (1, 2, 3):
        await talk.person.tap(f"shwalk:{step}")
    code = _code_in(talk.seen()[-1])
    await talk.person.tap("shwalk:4")
    return code


def _code_in(text: str) -> str:
    found = CODE_LINE.search(text)
    assert found is not None, text
    return found[1]


async def _connected(talk: Conversation, sheets: FakeSheets) -> None:
    await _agree(talk)
    code = await _walk_to_link(talk)
    sheets.add_sheet(SHEET_ID, a1=code)
    await talk.person.say(link_to(SHEET_ID))
    assert talk.seen()[-1] == EN.connected


async def test_sheet_with_assets_off_says_to_switch_them_on_first(talk: Conversation) -> None:
    await talk.person.say("/sheet")
    assert talk.seen()[-1] == EN.assets_first


async def test_agreeing_starts_the_walkthrough_with_what_it_takes(talk: Conversation) -> None:
    await talk.person.say("/aset")
    await talk.person.tap(_button(talk, "aon:1:"))
    await talk.person.say("/sheet")
    notice = talk.seen()[-1]
    await talk.person.tap(_button(talk, "shon:1:"))
    intro = talk.seen()[-1]
    assert "Google" in notice
    assert intro.startswith(WALK.intro_title) and "4. Send its link" in intro
    assert last_buttons(talk.session) == ["shwalk:1"]


async def test_agreeing_to_an_old_notice_shows_the_current_one_instead(
    talk: Conversation,
) -> None:
    await talk.person.say("/aset")
    await talk.person.tap(_button(talk, "aon:1:"))
    await talk.person.say("/sheet")
    current = talk.seen()[-1]
    await talk.person.tap("shon:1:0")  # a notice shown before the version changed
    assert talk.seen()[-1] == current
    assert any(data.startswith("shon:1:1") for data in last_buttons(talk.session))


async def test_step_1_opens_a_new_sheet_and_goes_on_with_done(talk: Conversation) -> None:
    await _agree(talk)
    await talk.person.tap("shwalk:1")
    step = talk.seen()[-1]
    markup = _last_markup(talk)
    assert markup is not None
    assert step.startswith("Step 1 of 4\nMake an empty sheet")
    assert [button.url for button in markup.inline_keyboard[0]] == ["https://sheets.new"]
    assert markup.inline_keyboard[1][0].callback_data == "shwalk:2"


async def test_step_2_shows_yosans_address_and_step_3_makes_the_code(
    talk: Conversation,
) -> None:
    await _agree(talk)
    await talk.person.tap("shwalk:1")
    await talk.person.tap("shwalk:2")
    share = talk.seen()[-1]
    codes_before_step_3 = await talk.count(sheet_link_codes)
    await talk.person.tap("shwalk:3")
    code = talk.seen()[-1]
    assert SERVICE_ACCOUNT in share and "Step 2 of 4" in share
    assert codes_before_step_3 == 0
    assert len(_code_in(code)) == 6 and "lasts 30 more minutes" in code


async def test_googles_button_names_are_bold(talk: Conversation) -> None:
    await _agree(talk)
    await talk.person.tap("shwalk:1")
    await talk.person.tap("shwalk:2")
    sent = talk.session.sent[-1]
    assert isinstance(sent, SendMessage)
    text = sent.text
    bold = [
        text[each.offset : each.offset + each.length]
        for each in sent.entities or []
        if each.type == "bold"
    ]
    assert {"Share", "Add people", "Editor", "Viewer", "Send"} <= set(bold)


async def test_step_4_waits_for_the_link_without_buttons(talk: Conversation) -> None:
    await _agree(talk)
    await _walk_to_link(talk)
    assert talk.seen()[-1].startswith("Step 4 of 4")
    assert _last_markup(talk) is None


async def test_not_shared_goes_back_to_step_2_and_done_check_again_connects(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await _agree(talk)
    code = await _walk_to_link(talk)
    await talk.person.say(link_to(SHEET_ID))  # not shared with Yosan yet
    refused = talk.seen()[-1]
    sheets.add_sheet(SHEET_ID, a1=code)  # the person shares it and types the code
    await talk.person.tap(_button(talk, "shchk"))
    assert refused.startswith(f"⚠️ {WALK.refused['cant_open']}\n\nStep 2 of 4")
    assert SERVICE_ACCOUNT in refused
    assert talk.seen()[-1] == EN.connected
    assert await talk.count(sheet_connections) == 1


@dataclass(frozen=True)
class Shared:
    """A sheet as the person shared it."""

    has_code: bool = True
    tab_titles: tuple[str, ...] = ("Sheet1",)
    shared_as: str = EDITOR


@pytest.mark.parametrize(
    ("shared", "problem", "step", "button"),
    [
        (Shared(has_code=False), "wrong_code", 3, "shchk"),
        (Shared(tab_titles=("Sheet1", "Budget")), "not_empty", 1, "shwalk:2"),
        (Shared(shared_as=VIEWER), "viewer_only", 2, "shchk"),
    ],
)
async def test_each_refusal_goes_back_to_the_step_that_fixes_it(
    talk: Conversation, sheets: FakeSheets, shared: Shared, problem: str, step: int, button: str
) -> None:
    await _agree(talk)
    code = await _walk_to_link(talk)
    a1 = code if shared.has_code else "NOPE22"
    sheets.add_sheet(SHEET_ID, a1=a1, tab_titles=shared.tab_titles, shared_as=shared.shared_as)
    await talk.person.say(link_to(SHEET_ID))
    refused = talk.seen()[-1]
    assert refused.startswith(f"⚠️ {WALK.refused[problem]}\n\nStep {step} of 4")
    assert last_buttons(talk.session)[-1] == button
    assert await talk.count(sheet_connections) == 0


async def test_a_wrong_code_shows_a_fresh_code_that_connects(
    talk: Conversation, sheets: FakeSheets
) -> None:
    """The live code may be one the web made since step 3, so the shown one is made anew."""
    await _agree(talk)
    old_code = await _walk_to_link(talk)
    sheets.add_sheet(SHEET_ID, a1="NOPE22")
    await talk.person.say(link_to(SHEET_ID))
    new_code = _code_in(talk.seen()[-1])
    sheets.sheets[SHEET_ID].values["Sheet1"] = [[new_code]]
    await talk.person.tap(_button(talk, "shchk"))
    assert new_code != old_code
    assert talk.seen()[-1] == EN.connected


async def test_an_expired_code_shows_the_new_one_on_step_3(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await _agree(talk)
    old_code = await _walk_to_link(talk)
    async with talk.databases.owner.begin() as connection:
        expired = datetime(2026, 1, 1, tzinfo=UTC)
        await connection.execute(sheet_link_codes.update().values(expires_at=expired))
    sheets.add_sheet(SHEET_ID, a1=old_code)
    await talk.person.say(link_to(SHEET_ID))
    refused = talk.seen()[-1]
    assert refused.startswith(f"⚠️ {WALK.refused['code_expired']}\n\nStep 3 of 4")
    assert _code_in(refused) != old_code


async def test_a_link_that_isnt_a_sheet_goes_back_to_step_4(talk: Conversation) -> None:
    await _agree(talk)
    await _walk_to_link(talk)
    await talk.person.say("https://example.com/my-sheet")
    refused = talk.seen()[-1]
    assert refused.startswith(f"⚠️ {WALK.refused['not_a_sheets_link']}\n\nStep 4 of 4")
    assert _last_markup(talk) is None  # another link is sent, so no 🔁


async def test_the_eleventh_check_in_an_hour_is_refused(talk: Conversation) -> None:
    await _agree(talk)
    await _walk_to_link(talk)
    for _ in range(10):
        await talk.person.say(link_to(SHEET_ID))
    await talk.person.say(link_to(SHEET_ID))
    assert talk.seen()[-1].startswith(f"⚠️ {WALK.refused['too_many_tries']}")
    assert _last_markup(talk) is None  # no 🔁: only waiting helps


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


async def test_a_paused_sheet_has_no_refresh_and_an_old_refresh_says_its_paused(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await _connected(talk, sheets)
    async with talk.databases.owner.begin() as connection:
        await connection.execute(sheet_connections.update().values(status="paused"))
    await talk.person.say("/sheet")
    buttons = last_buttons(talk.session)
    await talk.person.tap("shref")  # from a message shown before it was paused
    answered = [sent for sent in talk.session.sent if isinstance(sent, AnswerCallbackQuery)]
    assert EN.paused in talk.seen()[-1]
    assert not any(data.startswith("shref") for data in buttons)
    assert answered[-1].text == EN.paused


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
    code = await _walk_to_link(talk)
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


@pytest.mark.parametrize(
    ("failing_for", "is_said"),
    [(None, False), (timedelta(hours=23), False), (timedelta(hours=24), True)],
)
def test_google_not_answering_is_said_after_a_day_of_failing(
    failing_for: timedelta | None, is_said: bool
) -> None:
    now = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)
    failing_since = None if failing_for is None else (now - failing_for).isoformat()
    assert is_google_down(failing_since, now) is is_said
