"""The Google Sheet on Telegram (A6a), as scripted conversations against a fake Telegram and a
fake Google: `/sheet` in each state, and the connect walkthrough one step at a time with every
refusal sending the person back to the step that fixes it. A connected sheet's buttons and
losses are tests/bot/test_bot_sheet_manage.py's."""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from aiogram.methods import SendMessage

from ava.content.sheet_tables import sheet_connections, sheet_link_codes
from bot.sheet_cards import is_google_down
from bot.sheet_lines import EN
from bot.sheet_walk_lines import EN as WALK

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.bot_sheet_talk import (
    agree,
    button,
    code_in,
    last_markup,
    sheet_talk,
    walk_to_link,
)
from ..support.fake_telegram import last_buttons
from ..support.sheet_api_client import SHEET_ID, link_to
from ..support.sheet_fakes import EDITOR, SERVICE_ACCOUNT, VIEWER, FakeSheets


@pytest.fixture
async def sheets() -> FakeSheets:
    return FakeSheets()


@pytest.fixture
async def talk(
    databases: Databases, tmp_path: Path, sheets: FakeSheets
) -> AsyncGenerator[Conversation]:
    async with sheet_talk(databases, tmp_path, sheets) as conversation:
        yield conversation


async def test_sheet_with_assets_off_says_to_switch_them_on_first(talk: Conversation) -> None:
    await talk.person.say("/sheet")
    assert talk.seen()[-1] == EN.assets_first


async def test_agreeing_starts_the_walkthrough_with_what_it_takes(talk: Conversation) -> None:
    await talk.person.say("/aset")
    await talk.person.tap(button(talk, "aon:1:"))
    await talk.person.say("/sheet")
    notice = talk.seen()[-1]
    await talk.person.tap(button(talk, "shon:1:"))
    intro = talk.seen()[-1]
    assert "Google" in notice
    assert intro.startswith(WALK.intro_title) and "4. Send its link" in intro
    assert last_buttons(talk.session) == ["shwalk:1"]


async def test_agreeing_to_an_old_notice_shows_the_current_one_instead(
    talk: Conversation,
) -> None:
    await talk.person.say("/aset")
    await talk.person.tap(button(talk, "aon:1:"))
    await talk.person.say("/sheet")
    current = talk.seen()[-1]
    await talk.person.tap("shon:1:0")  # a notice shown before the version changed
    assert talk.seen()[-1] == current
    assert any(data.startswith("shon:1:1") for data in last_buttons(talk.session))


async def test_step_1_opens_a_new_sheet_and_goes_on_with_done(talk: Conversation) -> None:
    await agree(talk)
    await talk.person.tap("shwalk:1")
    step = talk.seen()[-1]
    markup = last_markup(talk)
    assert markup is not None
    assert step.startswith("Step 1 of 4\nMake an empty sheet")
    assert [button.url for button in markup.inline_keyboard[0]] == ["https://sheets.new"]
    assert markup.inline_keyboard[1][0].callback_data == "shwalk:2"


async def test_step_2_shows_yosans_address_and_step_3_makes_the_code(
    talk: Conversation,
) -> None:
    await agree(talk)
    await talk.person.tap("shwalk:1")
    await talk.person.tap("shwalk:2")
    share = talk.seen()[-1]
    codes_before_step_3 = await talk.count(sheet_link_codes)
    await talk.person.tap("shwalk:3")
    code = talk.seen()[-1]
    assert SERVICE_ACCOUNT in share and "Step 2 of 4" in share
    assert codes_before_step_3 == 0
    assert len(code_in(code)) == 6 and "lasts 30 more minutes" in code


async def test_googles_button_names_are_bold(talk: Conversation) -> None:
    await agree(talk)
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
    await agree(talk)
    await walk_to_link(talk)
    assert talk.seen()[-1].startswith("Step 4 of 4")
    assert last_markup(talk) is None


async def test_not_shared_goes_back_to_step_2_and_done_check_again_connects(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await agree(talk)
    code = await walk_to_link(talk)
    await talk.person.say(link_to(SHEET_ID))  # not shared with Yosan yet
    refused = talk.seen()[-1]
    sheets.add_sheet(SHEET_ID, a1=code)  # the person shares it and types the code
    await talk.person.tap(button(talk, "shchk"))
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
    await agree(talk)
    code = await walk_to_link(talk)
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
    await agree(talk)
    old_code = await walk_to_link(talk)
    sheets.add_sheet(SHEET_ID, a1="NOPE22")
    await talk.person.say(link_to(SHEET_ID))
    new_code = code_in(talk.seen()[-1])
    sheets.sheets[SHEET_ID].values["Sheet1"] = [[new_code]]
    await talk.person.tap(button(talk, "shchk"))
    assert new_code != old_code
    assert talk.seen()[-1] == EN.connected


async def test_an_expired_code_shows_the_new_one_on_step_3(
    talk: Conversation, sheets: FakeSheets
) -> None:
    await agree(talk)
    old_code = await walk_to_link(talk)
    async with talk.databases.owner.begin() as connection:
        expired = datetime(2026, 1, 1, tzinfo=UTC)
        await connection.execute(sheet_link_codes.update().values(expires_at=expired))
    sheets.add_sheet(SHEET_ID, a1=old_code)
    await talk.person.say(link_to(SHEET_ID))
    refused = talk.seen()[-1]
    assert refused.startswith(f"⚠️ {WALK.refused['code_expired']}\n\nStep 3 of 4")
    assert code_in(refused) != old_code


async def test_a_link_that_isnt_a_sheet_goes_back_to_step_4(talk: Conversation) -> None:
    await agree(talk)
    await walk_to_link(talk)
    await talk.person.say("https://example.com/my-sheet")
    refused = talk.seen()[-1]
    assert refused.startswith(f"⚠️ {WALK.refused['not_a_sheets_link']}\n\nStep 4 of 4")
    assert last_markup(talk) is None  # another link is sent, so no 🔁


async def test_the_eleventh_check_in_an_hour_is_refused(talk: Conversation) -> None:
    await agree(talk)
    await walk_to_link(talk)
    for _ in range(10):
        await talk.person.say(link_to(SHEET_ID))
    await talk.person.say(link_to(SHEET_ID))
    assert talk.seen()[-1].startswith(f"⚠️ {WALK.refused['too_many_tries']}")
    assert last_markup(talk) is None  # no 🔁: only waiting helps


async def test_an_everyday_message_while_waiting_is_still_an_entry(talk: Conversation) -> None:
    await agree(talk)
    await talk.person.say("kopi 35rb")
    assert any(data.startswith("save:") for data in last_buttons(talk.session))


async def test_sheet_says_nothing_until_assets_open(databases: Databases, tmp_path: Path) -> None:
    async with talk_to_bot(databases, tmp_path, sheets=FakeSheets()) as closed:
        await closed.agree_and_set_up()
        before = len(closed.seen())
        await closed.person.say("/sheet")
        assert len(closed.seen()) == before


async def test_without_a_google_key_sheet_says_it_isnt_available(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as no_key:
        await no_key.agree_and_set_up()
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


async def test_a_link_sent_while_a_report_waits_for_send_is_still_read_as_the_link(
    databases: Databases, tmp_path: Path, sheets: FakeSheets
) -> None:
    """Bug 135's review: typed text is read while a report waits for Send, links too."""
    async with talk_to_bot(
        databases, tmp_path, assets_open=True, sheets=sheets, is_reports_on=True
    ) as talk:
        await talk.agree_and_set_up()
        await talk.person.say("/lapor")  # it clears every wait, so it comes first
        await talk.person.tap(button(talk, "rpk:bug"))
        await talk.person.say("The sheet steps are long")
        await agree(talk)
        await walk_to_link(talk)
        await talk.person.say("https://example.com/my-sheet")
        assert talk.seen()[-1].startswith(f"⚠️ {WALK.refused['not_a_sheets_link']}")
