"""One person's sheet update (src/ava/sheet/update.py): what it writes, what it skips, and
what each of Google's refusals does to the connection and the queue (design, section 3)."""

import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import RowMapping, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.content.sheet_tables import sheet_connections, sheet_updates
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.sheet.connect import CheckLimit, SheetCheck, check_sheet
from ava.sheet.due import make_due
from ava.sheet.google import SheetsError, SheetsErrorKind
from ava.sheet.google_json import Request
from ava.sheet.link import new_code
from ava.sheet.render import SheetParts
from ava.sheet.render.view import SheetView
from ava.sheet.update import Outcome, update_sheet

from ...conftest import Databases
from ...support.sheet_fakes import VIEWER, FakeSheets
from ...support.sheet_people import (
    MASTER_KEY,
    Person,
    add_savings,
    connect_person,
    note_render,
    services_for,
)

NOW = datetime(2026, 12, 15, 3, tzinfo=UTC)
PRIVATE_SHEET_ID = "1SeCrEtShEeTiDfOrThePrIvAcYtEsT0123456789ab"
PRIVATE_NAME = "Tabungan rahasia Bu Sari"
FAILING_REQUEST = 2
NEW_SHEET_ID = "1TheNewSheetAfterGanti_abcdefghijklmnopqrs"


class RefusingSheets(FakeSheets):
    """Google refusing the write itself (400), naming the failing request."""

    async def batch_update(self, sheet_id: str, requests: Sequence[Request]) -> None:
        assert sheet_id in self.sheets and requests  # a real write reached Google
        raise SheetsError(SheetsErrorKind.REJECTED, 400, FAILING_REQUEST)


class SavingDuringWrite(FakeSheets):
    """A person saving a holding while Yosan's write is on its way to Google."""

    def __init__(self, app: AsyncEngine) -> None:
        super().__init__()
        self.app = app
        self.saver: uuid.UUID | None = None

    async def batch_update(self, sheet_id: str, requests: Sequence[Request]) -> None:
        await super().batch_update(sheet_id, requests)
        assert self.saver is not None
        async with self.app.begin() as connection:
            await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=self.saver))
            await add_savings(connection, self.saver, "baru", 1)


class ReplacedDuringWrite(FakeSheets):
    """A person replacing their sheet ("Ganti sheet") while Yosan's write to the old one is
    on its way to Google; the old write then lands, or Google answers it with an error."""

    def __init__(self, app: AsyncEngine, *, old_sheet_error: SheetsErrorKind | None) -> None:
        super().__init__()
        self.app = app
        self.old_sheet_error = old_sheet_error
        self.old: Person | None = None

    async def batch_update(self, sheet_id: str, requests: Sequence[Request]) -> None:
        old, self.old = self.old, None  # once
        if old is None or sheet_id != old.sheet_id:
            await super().batch_update(sheet_id, requests)
            return
        await self._connect_new_sheet(old.user_id)
        if self.old_sheet_error is not None:
            raise SheetsError(self.old_sheet_error, None, None)
        await super().batch_update(sheet_id, requests)

    async def _connect_new_sheet(self, user_id: uuid.UUID) -> None:
        owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
        async with self.app.begin() as connection:
            await scope_to(connection, owner, user_id)
            code = (await new_code(connection, MASTER_KEY, user_id, NOW)).code
        self.add_sheet(NEW_SHEET_ID, a1=code)
        link = f"https://docs.google.com/spreadsheets/d/{NEW_SHEET_ID}/edit"
        async with self.app.begin() as connection:
            await scope_to(connection, owner, user_id)
            check = SheetCheck(user_id, link, None, None, NOW)
            result = await check_sheet(connection, services_for(self), CheckLimit(), check)
        assert result.problem is None


async def _update(
    databases: Databases, sheets: FakeSheets, person: Person, at: datetime = NOW
) -> Outcome:
    return await update_sheet(databases.app, services_for(sheets), person.user_id, at, note_render)


async def _connection(databases: Databases, person: Person) -> RowMapping:
    async with databases.owner.connect() as connection:
        found = await connection.execute(
            select(sheet_connections).where(sheet_connections.c.user_id == person.user_id)
        )
        return found.mappings().one()


async def _queued(databases: Databases, person: Person) -> RowMapping | None:
    async with databases.owner.connect() as connection:
        found = await connection.execute(
            select(sheet_updates).where(sheet_updates.c.user_id == person.user_id)
        )
        return found.mappings().first()


async def _queue(databases: Databases, person: Person, at: datetime = NOW) -> None:
    async with databases.owner.begin() as connection:
        await make_due(connection, person.user_id, at)


async def test_an_update_writes_the_tabs_and_leaves_the_queue(databases: Databases) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    await _queue(databases, person)
    assert await _update(databases, sheets, person) == Outcome.WRITTEN
    assert len(sheets.sheets[person.sheet_id].batches) == 1
    assert (await _connection(databases, person))["written_at"] == NOW
    assert await _queued(databases, person) is None


async def test_the_same_tabs_twice_are_written_once(databases: Databases) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    await _update(databases, sheets, person)
    later = await _update(databases, sheets, person, NOW + timedelta(hours=6))
    assert later == Outcome.SKIPPED_SAME
    assert len(sheets.sheets[person.sheet_id].batches) == 1


async def test_a_deleted_tab_is_copied_in_again_and_kept(databases: Databases) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    sheet = sheets.sheets[person.sheet_id]
    old_summary = sheet.tabs.pop(0).tab_id
    assert await _update(databases, sheets, person) == Outcome.WRITTEN
    new_summary = (await _connection(databases, person))["summary_tab_id"]
    assert new_summary != old_summary
    assert new_summary in {tab.tab_id for tab in sheet.tabs}
    into_sheet = [call.method for call in sheets.writes() if call.sheet_id == person.sheet_id]
    assert into_sheet == ["copy_tab", "batch_update"]


async def test_a_tab_copied_in_again_is_reused_after_a_write_that_failed(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    sheet = sheets.sheets[person.sheet_id]
    sheet.tabs.pop(0)
    sheets.fail_on("batch_update", SheetsErrorKind.BUSY)
    assert await _update(databases, sheets, person) == Outcome.RETRY
    assert await _update(databases, sheets, person) == Outcome.WRITTEN
    copies = [tab.title for tab in sheet.tabs if tab.title.startswith("Copy of")]
    assert copies == ["Copy of Ringkasan"]  # one copy, not a stray one per failed try


async def test_a_sheet_google_cannot_find_is_lost(databases: Databases) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    await _queue(databases, person)
    del sheets.sheets[person.sheet_id]
    assert await _update(databases, sheets, person) == Outcome.LOST
    connection = await _connection(databases, person)
    assert (connection["status"], connection["lost_reason"]) == ("lost", "not_found")
    assert connection["lost_at"] == NOW
    assert await _queued(databases, person) is None


async def test_a_sheet_changed_to_viewer_is_lost(databases: Databases) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    sheets.sheets[person.sheet_id].shared_as = VIEWER
    assert await _update(databases, sheets, person) == Outcome.LOST
    assert (await _connection(databases, person))["lost_reason"] == "forbidden"


async def test_a_refused_request_pauses_the_sheet_and_logs_its_index(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    sheets = RefusingSheets()
    person = await connect_person(databases.owner, sheets)
    await _queue(databases, person)
    with caplog.at_level(logging.ERROR):
        assert await _update(databases, sheets, person) == Outcome.PAUSED
    assert (await _connection(databases, person))["status"] == "paused"
    assert await _queued(databases, person) is None
    assert f"request {FAILING_REQUEST}, rejected" in caplog.text


async def test_google_unavailable_is_tried_again_in_a_minute(databases: Databases) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    sheets.fail_next(SheetsErrorKind.UNAVAILABLE)
    assert await _update(databases, sheets, person) == Outcome.RETRY
    queued = await _queued(databases, person)
    assert queued is not None
    assert (queued["tries"], queued["due_at"]) == (1, NOW + timedelta(minutes=1))
    assert (queued["failing_since"], queued["last_error"]) == (NOW, "unavailable")


async def test_after_ten_failures_in_a_row_it_is_tried_every_15_minutes(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    first_failure = NOW - timedelta(minutes=9)
    await _queue(databases, person)
    async with databases.owner.begin() as connection:
        await connection.execute(update(sheet_updates).values(tries=9, failing_since=first_failure))
    sheets.fail_next(SheetsErrorKind.UNAVAILABLE)
    await _update(databases, sheets, person)
    queued = await _queued(databases, person)
    assert queued is not None
    assert (queued["tries"], queued["due_at"]) == (10, NOW + timedelta(minutes=15))
    assert queued["failing_since"] == first_failure


async def test_a_formula_like_name_reaches_the_render_as_plain_text(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    async with databases.owner.begin() as connection:
        await add_savings(connection, person.user_id, "=SUM(1)", 5_000)
    seen: list[SheetView] = []

    def render(view: SheetView) -> SheetParts:
        seen.append(view)
        return note_render(view)

    await update_sheet(databases.app, services_for(sheets), person.user_id, NOW, render)
    assert [holding.name for holding in seen[-1].holdings] == ["=SUM(1)"]


async def test_a_save_during_the_write_keeps_the_sheet_due(databases: Databases) -> None:
    sheets = SavingDuringWrite(databases.app)
    person = await connect_person(databases.owner, sheets)
    sheets.saver = person.user_id
    await _queue(databases, person)
    assert await _update(databases, sheets, person) == Outcome.WRITTEN
    assert await _queued(databases, person) is not None


async def test_a_person_without_a_connected_sheet_leaves_the_queue(databases: Databases) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    await _queue(databases, person)
    async with databases.owner.begin() as connection:
        await connection.execute(update(sheet_connections).values(status="lost"))
    assert await _update(databases, sheets, person) == Outcome.GONE
    assert await _queued(databases, person) is None
    assert sheets.calls == []


async def test_a_run_logs_and_traces_no_sheet_id_or_value(
    databases: Databases, caplog: pytest.LogCaptureFixture, spans: InMemorySpanExporter
) -> None:
    sheets = RefusingSheets()
    person = await connect_person(databases.owner, sheets, PRIVATE_SHEET_ID)
    async with databases.owner.begin() as connection:
        await add_savings(connection, person.user_id, PRIVATE_NAME, 123_456_789)
    with caplog.at_level(logging.DEBUG):
        await _update(databases, sheets, person)
    finished = spans.get_finished_spans()
    traced = " ".join(f"{span.name} {span.attributes} {span.events}" for span in finished)
    for private in (PRIVATE_SHEET_ID, PRIVATE_NAME, "123456789"):
        assert private not in caplog.text
        assert private not in traced
    assert "sheet.update" in traced


async def test_a_write_to_a_replaced_sheet_keeps_the_new_sheets_tab_ids(
    databases: Databases,
) -> None:
    sheets = ReplacedDuringWrite(databases.app, old_sheet_error=None)
    person = await connect_person(databases.owner, sheets)
    sheets.old = person
    await _update(databases, sheets, person)
    connection = await _connection(databases, person)
    new_tabs = {tab.tab_id for tab in sheets.sheets[NEW_SHEET_ID].tabs}
    assert {connection["summary_tab_id"], connection["holdings_tab_id"]} <= new_tabs
    assert connection["written_hash"] is None  # the new sheet hasn't been written yet


async def test_a_lost_replaced_sheet_leaves_the_new_sheet_connected_and_due(
    databases: Databases,
) -> None:
    sheets = ReplacedDuringWrite(databases.app, old_sheet_error=SheetsErrorKind.NOT_FOUND)
    person = await connect_person(databases.owner, sheets)
    sheets.old = person
    await _update(databases, sheets, person)
    assert (await _connection(databases, person))["status"] == "connected"
    assert await _queued(databases, person) is not None  # the new sheet's first write


async def test_an_unavailable_replaced_sheet_leaves_the_new_sheets_first_write_as_queued(
    databases: Databases,
) -> None:
    sheets = ReplacedDuringWrite(databases.app, old_sheet_error=SheetsErrorKind.UNAVAILABLE)
    person = await connect_person(databases.owner, sheets)
    sheets.old = person
    await _update(databases, sheets, person)
    queued = await _queued(databases, person)
    assert queued is not None
    assert (queued["tries"], queued["last_error"]) == (0, None)  # not the old sheet's failure
