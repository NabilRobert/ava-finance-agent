"""The Google Sheet on WhatsApp (D120): "sheet" shows its state, "perbarui sheet" updates it
and "sheet mati" disconnects it after one "ya". Connecting is the web's: the chat only links
to its page."""

import re
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from ava.content.asset_tables import feature_choices
from ava.content.sheet_tables import sheet_updates
from ava.metadata.vocabulary import AgreementChannel, Feature
from ava.sheet.google import SheetsErrorKind
from bot.lines_id import ID as BOT_ID
from bot.sheet_walk_lines import WALK_LINES
from whatsapp.lines import ID as OWN
from whatsapp.sheet_lines import SHEET_LINES, WHATSAPP_SHEET_LINES
from whatsapp.words import read_open_word

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.sheet_api_client import SHEET_ID, SHEET_ON, link_to, sheet_path
from ..support.sheet_fakes import EDITOR, VIEWER
from ..support.whatsapp_assets import drafted_entries, someone_with_assets
from ..support.whatsapp_fixtures import WEB_URL
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_sheet import SheetChat, sheet_chat
from ..support.whatsapp_talk import talk

ID = SHEET_LINES["id"]
OWN_SHEET = WHATSAPP_SHEET_LINES["id"]
SHEET_PAGE_LINK = re.compile(rf"^{re.escape(WEB_URL)}/sheet#signin=\S+$", re.MULTILINE)


@pytest.fixture
async def person(databases: Databases) -> AsyncGenerator[SheetChat]:
    async with sheet_chat(databases) as chat:
        yield chat


@pytest.fixture
async def owner(person: SheetChat) -> SheetChat:
    """The same person, their sheet connected."""
    await person.connect_sheet()
    return person


async def test_with_no_sheet_the_link_opens_the_webs_sheet_page_and_the_code_is_alone(
    person: SheetChat,
) -> None:
    link, code = await person.say("sheet")
    assert link.startswith(OWN_SHEET.connect_on_web)
    assert SHEET_PAGE_LINK.search(link) is not None
    assert "*sheet*" in link  # what to send for another link
    assert re.fullmatch(r"\d{6}", code)


async def test_updating_with_no_sheet_leads_to_the_web_too(person: SheetChat) -> None:
    link, _ = await person.say("perbarui sheet")
    assert SHEET_PAGE_LINK.search(link) is not None


async def test_disconnecting_with_no_sheet_asks_nothing(person: SheetChat) -> None:
    assert await person.say("sheet mati") == [ID.gone]


async def test_a_connected_sheet_shows_its_link_its_update_and_the_two_words(
    owner: SheetChat,
) -> None:
    [not_written] = await owner.say("sheet")
    await owner.write_sheet()
    [shown] = await owner.say("sheet")
    assert ID.not_written_yet in not_written
    assert shown.startswith(f"{ID.sheet_at}\n{link_to(SHEET_ID)}\n{ID.updated.split('{')[0]}")
    assert ID.read_only in shown
    assert "*perbarui sheet*" in shown and "*sheet mati*" in shown


async def test_a_paused_sheet_says_so_and_how_to_try_again(owner: SheetChat) -> None:
    await owner.pause_sheet()
    [shown] = await owner.say("sheet")
    assert link_to(SHEET_ID) in shown and ID.paused in shown
    assert OWN_SHEET.update_hint.format(update="perbarui sheet") not in shown


async def test_google_failing_for_a_day_is_said_under_the_sheet(owner: SheetChat) -> None:
    await owner.say("perbarui sheet")  # puts it in the queue
    long_ago = datetime.now(UTC) - timedelta(days=2)
    async with owner.databases.owner.begin() as connection:
        await connection.execute(update(sheet_updates).values(failing_since=long_ago))
    [shown] = await owner.say("sheet")
    assert ID.google_down in shown


@pytest.mark.parametrize(("shared_as", "said"), [(None, "not_found"), (VIEWER, "forbidden")])
async def test_a_lost_sheet_says_why_once(
    owner: SheetChat, shared_as: str | None, said: str
) -> None:
    """Its notice is the same text, so the reply isn't followed by it."""
    await owner.lose_sheet()
    owner.sheets.sheets[SHEET_ID].shared_as = shared_as
    if shared_as is not None:
        await owner.say("perbarui sheet")  # the next write finds it is view-only
    expected = ID.lost_forbidden if said == "forbidden" else ID.lost_not_found
    assert await owner.say("sheet") == [expected]


async def test_no_line_tells_a_whatsapp_person_to_tap() -> None:
    for lines in SHEET_LINES.values():
        assert "🔁" not in f"{lines.paused}{lines.lost_not_found}{lines.lost_forbidden}"


async def test_updating_now_works_once_a_minute(owner: SheetChat) -> None:
    first, second = await owner.say("perbarui sheet"), await owner.say("perbarui sheet")
    assert (first, second) == ([ID.refreshing], [ID.refreshed_recently])


async def test_a_sheet_shared_again_comes_back(owner: SheetChat) -> None:
    await owner.lose_sheet()
    owner.sheets.sheets[SHEET_ID].shared_as = EDITOR
    assert await owner.say("perbarui sheet") == [ID.back]


async def test_a_sheet_still_unshared_says_what_is_wrong_and_nothing_twice(
    owner: SheetChat,
) -> None:
    await owner.lose_sheet()
    assert await owner.say("perbarui sheet") == [ID.lost_not_found]
    assert await owner.say("bantuan") != [ID.lost_not_found]


async def test_a_paused_sheet_google_still_refuses_stays_paused(owner: SheetChat) -> None:
    await owner.pause_sheet()
    owner.sheets.fail_on("batch_update", SheetsErrorKind.REJECTED)
    assert await owner.say("perbarui sheet") == [ID.still_paused]


async def test_google_not_answering_a_retry_is_said(owner: SheetChat) -> None:
    await owner.pause_sheet()
    owner.sheets.fail_next(SheetsErrorKind.BUSY)
    assert await owner.say("perbarui sheet") == [WALK_LINES["id"].refused["google_busy"]]


async def test_disconnecting_asks_once_and_leaves_a_last_line_in_the_sheet(
    owner: SheetChat,
) -> None:
    [asked] = await owner.say("sheet mati")
    assert asked.startswith(ID.disconnect_question)
    assert await owner.is_connected()
    assert await owner.say("ya") == [ID.disconnected]
    assert not await owner.is_connected()
    assert "Yosan berhenti memperbarui sheet ini" in str(owner.sheets.sheets[SHEET_ID].batches[-1])


async def test_the_switch_is_recorded_as_whatsapps(owner: SheetChat) -> None:
    await owner.say("sheet mati")
    await owner.say("ya")
    query = select(feature_choices.c.channel).where(
        feature_choices.c.feature == Feature.GOOGLE_SHEET, feature_choices.c.is_on.is_(False)
    )
    async with owner.databases.owner.connect() as connection:
        assert (await connection.scalars(query)).all() == [AgreementChannel.WHATSAPP]


async def test_batal_keeps_the_sheet(owner: SheetChat) -> None:
    await owner.say("sheet mati")
    assert await owner.say("batal") == [ID.cancelled]
    await owner.say("ya")
    assert await owner.is_connected()


@pytest.mark.parametrize("between", ["bantuan", "hapus data", "pengaturan", "aset mati"])
async def test_another_question_or_word_closes_the_disconnect_question(
    owner: SheetChat, between: str
) -> None:
    """Whatever "ya" answers after it, it isn't the sheet."""
    await owner.say("sheet mati")
    await owner.say(between)
    await owner.say("batal")
    await owner.say("ya")
    assert await owner.is_connected()


async def test_the_newer_of_two_questions_is_the_one_ya_answers(owner: SheetChat) -> None:
    await owner.say("aset mati")
    await owner.say("sheet mati")
    assert await owner.say("ya") == [ID.disconnected]
    assert await owner.say("sheet mati") == [ID.gone]  # assets stayed on


async def test_ya_answers_the_question_and_leaves_an_open_draft_for_the_next_one(
    owner: SheetChat,
) -> None:
    await owner.say("emas 10 gram")
    await owner.say("sheet mati")
    assert await owner.say("ya") == [ID.disconnected]
    [saved] = await owner.say("ya")
    assert "emas" in saved


async def test_after_a_restart_ya_disconnects_nothing(
    databases: Databases, owner: SheetChat
) -> None:
    await owner.say("sheet mati")
    async with talk(databases.app, is_assets_open=True) as restarted:
        await restarted.say(owner.lid, "ya")
    assert await owner.is_connected()


async def test_a_sheet_disconnected_on_the_web_meanwhile_ends_the_same(owner: SheetChat) -> None:
    await owner.say("sheet mati")
    off = {**SHEET_ON, "is_on": False}
    path = sheet_path(owner.user_id, "/choice")
    assert (await owner.chat.ava.post(path, json=off, headers=headers())).is_success
    assert await owner.say("ya") == [ID.disconnected]


async def test_someone_paused_may_look_and_disconnect_but_not_update(owner: SheetChat) -> None:
    await owner.set_frozen(True)
    *_, shown = await owner.say("sheet")  # after the pause notice
    updated = await owner.say("perbarui sheet")
    await owner.say("sheet mati")
    ended = await owner.say("ya")
    assert link_to(SHEET_ID) in shown
    assert updated == [BOT_ID.frozen]
    assert ended == [ID.disconnected]


async def test_with_assets_off_it_says_assets_come_first(databases: Databases) -> None:
    async with sheet_chat(databases) as chat:
        await chat.say("aset mati")
        await chat.say("1")
        assert await chat.say("sheet") == [ID.assets_first]


async def test_with_no_google_key_it_says_the_sheet_isnt_available(databases: Databases) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        _, lid = await someone_with_assets(databases, chat)
        assert await chat.say(lid, "sheet") == [SHEET_LINES["en"].unavailable]


async def test_while_assets_are_closed_only_the_slash_command_is_answered(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        assert await chat.say(lid, "/sheet") == [OWN.not_on_whatsapp]
    for word in ("sheet", "perbarui sheet", "sheet mati"):  # read as any other message
        assert read_open_word(word, is_assets_open=False) is None


@pytest.mark.parametrize("text", ["beli sheet masker 20rb", "sheet masker 20rb", "bed sheet 150rb"])
async def test_a_sheet_that_was_bought_is_an_entry(person: SheetChat, text: str) -> None:
    await person.say(text)
    [entry] = await drafted_entries(person.databases, person.user_id)
    assert "sheet" in entry.name
