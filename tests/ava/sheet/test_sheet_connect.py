"""Connecting a sheet (design, section 1): each check refuses on its own, in the design's
order, and a sheet that passes them all is built, sealed and queued, on FakeSheets."""

import asyncio
import uuid
from contextlib import suppress
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from ava.content.sheet_tables import SheetLanguage, SheetTheme, sheet_connections, sheet_updates
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.owner_scope import scope_to
from ava.sheet.connect import CheckLimit, CheckResult, ConnectProblem, SheetCheck, check_sheet
from ava.sheet.google import SheetsErrorKind
from ava.sheet.link import new_code, stored_code
from ava.sheet.sealing import open_sheet_id
from ava.sheet.services import SheetServices
from tests.conftest import Databases
from tests.support.ava_client import add_person
from tests.support.sheet_fakes import TEMPLATE_ID, VIEWER, FakeSheets
from tests.support.sheet_json import int_at, object_or_empty, text_at

MASTER_KEY = b"k" * 32
NOW = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
SHEET_ID = "1PersonsOwnSheet_abcdefghijklmnopqrstuvwxyz"
OTHER_SHEET_ID = "1AnotherEmptySheet_abcdefghijklmnopqrstuvwx"
BOTH_READ_WAIT_SECONDS = 0.5  # long enough for a second check running alongside to read


class BothReadFirst(FakeSheets):
    """Two checks at once both read the sheet before either copies a tab, as Google's
    latency allows; a check that had to wait its turn reads alone, after the wait."""

    def __init__(self) -> None:
        super().__init__()
        self.reads = 0
        self.both_read = asyncio.Event()

    async def read_values(self, sheet_id: str, cell_range: str) -> list[list[object]]:
        values = await super().read_values(sheet_id, cell_range)
        self.reads += 1
        if self.reads == 2:
            self.both_read.set()
        with suppress(TimeoutError):
            await asyncio.wait_for(self.both_read.wait(), BOTH_READ_WAIT_SECONDS)
        return values


def _link(sheet_id: str = SHEET_ID) -> str:
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit#gid=0"


def _services(sheets: FakeSheets) -> SheetServices:
    sheets.add_template()
    return SheetServices(sheets, {SheetTheme.FF4: TEMPLATE_ID}, MASTER_KEY)


async def _code_for(databases: Databases, user_id: uuid.UUID, at: datetime = NOW) -> str:
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
        return (await new_code(connection, MASTER_KEY, user_id, at)).code


async def _person_with_code(databases: Databases, at: datetime = NOW) -> tuple[uuid.UUID, str]:
    user_id = await add_person(databases.app)
    return user_id, await _code_for(databases, user_id, at)


async def _check(
    databases: Databases,
    services: SheetServices,
    user_id: uuid.UUID,
    link: str = "",
    limit: CheckLimit | None = None,
) -> CheckResult:
    check = SheetCheck(user_id, link or _link(), None, None, NOW)
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
        return await check_sheet(connection, services, limit or CheckLimit(), check)


async def test_a_link_that_isnt_a_sheets_link_is_refused_without_calling_google(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    user_id, _ = await _person_with_code(databases)
    result = await _check(databases, _services(sheets), user_id, "https://example.com/sheet")
    assert (result.problem, sheets.calls) == (ConnectProblem.NOT_A_SHEETS_LINK, [])


async def test_a_sheet_not_shared_with_yosan_is_refused_as_cant_open(databases: Databases) -> None:
    sheets = FakeSheets()
    user_id, code = await _person_with_code(databases)
    sheets.add_sheet(SHEET_ID, a1=code, shared_as=None)
    result = await _check(databases, _services(sheets), user_id)
    assert result.problem == ConnectProblem.CANT_OPEN


async def test_a_different_a1_is_refused_as_the_wrong_code(databases: Databases) -> None:
    sheets = FakeSheets()
    user_id, _ = await _person_with_code(databases)
    sheets.add_sheet(SHEET_ID, a1="ABCDEF")
    result = await _check(databases, _services(sheets), user_id)
    assert result.problem == ConnectProblem.WRONG_CODE


async def test_a_wrong_code_on_a_full_sheet_reports_the_code_not_the_contents(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    user_id, _ = await _person_with_code(databases)
    sheets.add_sheet(SHEET_ID, a1="Budget 2026", tab_titles=("Budget", "Notes"))
    result = await _check(databases, _services(sheets), user_id)
    assert result.problem == ConnectProblem.WRONG_CODE


async def test_a_sheet_with_other_tabs_is_refused_as_not_empty(databases: Databases) -> None:
    sheets = FakeSheets()
    user_id, code = await _person_with_code(databases)
    sheets.add_sheet(SHEET_ID, a1=code, tab_titles=("Sheet1", "Sheet2"))
    result = await _check(databases, _services(sheets), user_id)
    assert result.problem == ConnectProblem.NOT_EMPTY


async def test_a_sheet_with_more_than_a1_filled_is_refused_as_not_empty(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    user_id, code = await _person_with_code(databases)
    sheets.add_sheet(SHEET_ID).values["Sheet1"] = [[code], ["", "rent"]]
    result = await _check(databases, _services(sheets), user_id)
    assert (result.problem, sheets.writes()) == (ConnectProblem.NOT_EMPTY, [])


async def test_a_viewer_share_is_refused_at_the_first_write(databases: Databases) -> None:
    sheets = FakeSheets()
    user_id, code = await _person_with_code(databases)
    sheets.add_sheet(SHEET_ID, a1=code, shared_as=VIEWER)
    result = await _check(databases, _services(sheets), user_id)
    assert result.problem == ConnectProblem.VIEWER_ONLY


async def test_an_expired_code_is_refused_with_a_new_one_and_nothing_built(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    user_id, code = await _person_with_code(databases, NOW - timedelta(minutes=31))
    sheets.add_sheet(SHEET_ID, a1=code)
    result = await _check(databases, _services(sheets), user_id)
    assert result.problem == ConnectProblem.CODE_EXPIRED
    assert result.new_code is not None and result.new_code.expires_at > NOW
    assert sheets.writes() == []


async def test_google_not_answering_is_refused_as_busy(databases: Databases) -> None:
    sheets = FakeSheets()
    user_id, code = await _person_with_code(databases)
    sheets.add_sheet(SHEET_ID, a1=code)
    sheets.fail_next(SheetsErrorKind.UNAVAILABLE)
    result = await _check(databases, _services(sheets), user_id)
    assert result.problem == ConnectProblem.GOOGLE_BUSY


async def test_the_eleventh_check_in_an_hour_is_refused_before_calling_google(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    services, limit = _services(sheets), CheckLimit()
    user_id, _ = await _person_with_code(databases)
    sheets.add_sheet(SHEET_ID, a1="ABCDEF")
    for _ in range(10):
        await _check(databases, services, user_id, limit=limit)
    calls_before = len(sheets.calls)
    eleventh = await _check(databases, services, user_id, limit=limit)
    assert (eleventh.problem, len(sheets.calls)) == (ConnectProblem.TOO_MANY_TRIES, calls_before)


async def test_a_check_reads_the_sheet_at_most_twice(databases: Databases) -> None:
    sheets = FakeSheets()
    user_id, _ = await _person_with_code(databases)
    sheets.add_sheet(SHEET_ID, a1="ABCDEF")
    await _check(databases, _services(sheets), user_id)
    assert [call.method for call in sheets.calls] == ["read_spreadsheet", "read_values"]


async def test_a_passing_sheet_gets_the_templates_tabs_in_place_of_its_own(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    user_id, code = await _person_with_code(databases)
    sheet = sheets.add_sheet(SHEET_ID, a1=f" {code.lower()} ")
    result = await _check(databases, _services(sheets), user_id)
    assert result == CheckResult(None)
    assert [tab.title for tab in sheet.tabs] == ["Ringkasan", "Aset & Hutang"]


async def test_a_passing_sheet_has_the_templates_rows_cleared_and_filled_before_connected(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    user_id, code = await _person_with_code(databases)
    sheet = sheets.add_sheet(SHEET_ID, a1=code)
    empty_tab = sheet.tabs[0].tab_id
    await _check(databases, _services(sheets), user_id)
    copied = {tab.tab_id for tab in sheet.tabs}
    [batch] = sheet.batches  # one request: the empty tab deleted and both copies filled
    assert batch[0] == {"deleteSheet": {"sheetId": empty_tab}}
    cleared = {
        int_at(request, "updateCells", "range", "sheetId")
        for request in batch
        if set(object_or_empty(request, "updateCells", "range")) == {"sheetId"}
    }
    assert cleared == copied
    titles = {
        text_at(request, "updateSheetProperties", "properties", "title")
        for request in batch
        if "updateSheetProperties" in request
    }
    assert titles == {"Ringkasan", "Aset & Hutang"}


async def test_a_passing_sheet_is_saved_sealed_and_made_due_now(databases: Databases) -> None:
    sheets = FakeSheets()
    user_id, code = await _person_with_code(databases)
    sheet = sheets.add_sheet(SHEET_ID, a1=code)
    await _check(databases, _services(sheets), user_id)
    async with databases.owner.begin() as connection:
        saved = (await connection.execute(select(sheet_connections))).mappings().one()
        due_at = await connection.scalar(select(sheet_updates.c.due_at))
        opened = await open_sheet_id(connection, MASTER_KEY, user_id, saved["sealed_sheet_id"])
        code_left = await stored_code(connection, user_id)
    assert SHEET_ID.encode() not in saved["sealed_sheet_id"] and opened == SHEET_ID
    assert [saved["summary_tab_id"], saved["holdings_tab_id"]] == [tab.tab_id for tab in sheet.tabs]
    assert (saved["theme"], saved["language"]) == (SheetTheme.FF4, SheetLanguage.ID)
    assert (due_at, code_left) == (NOW, None)


async def test_a_new_sheet_that_passes_replaces_the_connected_one(databases: Databases) -> None:
    sheets = FakeSheets()
    services = _services(sheets)
    user_id, code = await _person_with_code(databases)
    sheets.add_sheet(SHEET_ID, a1=code)
    await _check(databases, services, user_id)
    sheets.add_sheet(OTHER_SHEET_ID, a1=await _code_for(databases, user_id))
    result = await _check(databases, services, user_id, _link(OTHER_SHEET_ID))
    async with databases.owner.begin() as connection:
        rows = (await connection.execute(select(sheet_connections))).mappings().all()
        opened = await open_sheet_id(connection, MASTER_KEY, user_id, rows[0]["sealed_sheet_id"])
    assert (result.problem, len(rows), opened) == (None, 1, OTHER_SHEET_ID)


async def test_a_build_that_fails_halfway_leaves_only_the_persons_tab(databases: Databases) -> None:
    sheets = FakeSheets()
    user_id, code = await _person_with_code(databases)
    sheet = sheets.add_sheet(SHEET_ID, a1=code)
    sheets.fail_on("batch_update", SheetsErrorKind.UNAVAILABLE)
    result = await _check(databases, _services(sheets), user_id)
    assert (result.problem, [tab.title for tab in sheet.tabs]) == (
        ConnectProblem.GOOGLE_BUSY,
        ["Sheet1"],
    )


async def test_a_replaced_sheet_starts_with_a_fresh_queue_row(databases: Databases) -> None:
    sheets = FakeSheets()
    services = _services(sheets)
    user_id, code = await _person_with_code(databases)
    sheets.add_sheet(SHEET_ID, a1=code)
    await _check(databases, services, user_id)
    async with databases.owner.begin() as connection:
        await connection.execute(sheet_updates.update().values(tries=7, last_error="unavailable"))
    sheets.add_sheet(OTHER_SHEET_ID, a1=await _code_for(databases, user_id))
    await _check(databases, services, user_id, _link(OTHER_SHEET_ID))
    async with databases.owner.begin() as connection:
        row = (await connection.execute(select(sheet_updates))).mappings().one()
    assert (row["tries"], row["last_error"], row["due_at"]) == (0, None, NOW)


async def test_a_link_checked_twice_at_once_builds_the_tabs_once(databases: Databases) -> None:
    sheets = BothReadFirst()
    services = _services(sheets)
    user_id, code = await _person_with_code(databases)
    sheet = sheets.add_sheet(SHEET_ID, a1=code)
    results = await asyncio.gather(
        _check(databases, services, user_id), _check(databases, services, user_id)
    )
    assert len(sheet.tabs) == 2  # Ringkasan and Aset & Hutang, once
    assert [result.problem for result in results].count(None) == 1
