"""The Catatan tabs against the real database (sheet 2.1, section 2): migration 0041's trigger
queues a sheet on an entry change only while the tabs are on; an update copies both tabs in
from the template, records them and protects them once; only the person's own entries in the
window are written; and an entry keeps where it came from (D63)."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import RowMapping, delete, select

from ava.content.asset_tables import feature_choices
from ava.content.chat_tables import ChatChannel
from ava.content.sheet_tables import sheet_connections, sheet_updates
from ava.content.tables import attachments, ledger_entries
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import Feature, OwnerKind
from ava.sheet.render import SheetParts, render_parts
from ava.sheet.render.holding_rows import FIRST_ROW
from ava.sheet.render.view import SheetView
from ava.sheet.update import Outcome, update_sheet

from ...conftest import Databases
from ...support.sheet_fakes import FakeSheets
from ...support.sheet_people import Person, connect_person, services_for

NOW = datetime(2026, 12, 14, 3, 0, tzinfo=UTC)


async def switch_entries(databases: Databases, user_id: uuid.UUID, *, is_on: bool) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            feature_choices.insert().values(
                choice_id=uuid.uuid4(), user_id=user_id, feature=Feature.GOOGLE_SHEET_ENTRIES,
                is_on=is_on, notice_version=1, channel="web", chosen_at=datetime.now(UTC),
            )
        )  # fmt: skip


async def add_entry(
    databases: Databases,
    user_id: uuid.UUID,
    name: str,
    on: date = date(2026, 12, 1),
    **more: object,
) -> uuid.UUID:
    """An entry saved the way the app saves one: Yosan's login, scoped to the person."""
    entry_id = uuid.uuid4()
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=entry_id, user_id=user_id, transaction_name=name,
                amount_minor=25_000, currency="IDR", occurred_on=on, **more,
            )
        )  # fmt: skip
    return entry_id


async def _attach_receipt(
    databases: Databases, user_id: uuid.UUID, entry_id: uuid.UUID
) -> uuid.UUID:
    receipt_id = uuid.uuid4()
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
        await connection.execute(
            attachments.insert().values(
                attachment_id=receipt_id, request_id=uuid.uuid4(), entry_id=entry_id,
                owner_kind=OwnerKind.USER, owner_id=user_id, document_type="receipt",
                media_type="image/webp", size_bytes=1, created_at=datetime.now(UTC),
            )
        )  # fmt: skip
    return receipt_id


async def _drop_queue(databases: Databases) -> None:
    """The sheet's write ran: nothing is due any more."""
    async with databases.owner.begin() as connection:
        await connection.execute(delete(sheet_updates))


async def _queued(databases: Databases, user_id: uuid.UUID) -> RowMapping | None:
    async with databases.owner.connect() as connection:
        found = await connection.execute(
            select(sheet_updates).where(sheet_updates.c.user_id == user_id)
        )
        return found.mappings().first()


async def _connection(databases: Databases, user_id: uuid.UUID) -> RowMapping:
    async with databases.owner.connect() as connection:
        found = await connection.execute(
            select(sheet_connections).where(sheet_connections.c.user_id == user_id)
        )
        return found.mappings().one()


async def _person_with_entries_on(databases: Databases, sheets: FakeSheets) -> Person:
    person = await connect_person(databases.owner, sheets)
    await switch_entries(databases, person.user_id, is_on=True)
    return person


async def test_with_catatan_off_an_entry_change_queues_nothing(databases: Databases) -> None:
    person = await connect_person(databases.owner, FakeSheets())
    await add_entry(databases, person.user_id, "Kopi")
    assert await _queued(databases, person.user_id) is None


async def test_with_catatan_on_an_entry_change_makes_the_sheet_due(databases: Databases) -> None:
    person = await _person_with_entries_on(databases, FakeSheets())
    await add_entry(databases, person.user_id, "Kopi")
    assert await _queued(databases, person.user_id) is not None


async def test_with_catatan_on_a_receipt_attached_later_makes_the_sheet_due(
    databases: Databases,
) -> None:
    person = await _person_with_entries_on(databases, FakeSheets())
    entry_id = await add_entry(databases, person.user_id, "Kopi")
    await _drop_queue(databases)
    await _attach_receipt(databases, person.user_id, entry_id)
    assert await _queued(databases, person.user_id) is not None


async def test_with_catatan_on_a_receipt_deleted_makes_the_sheet_due(databases: Databases) -> None:
    person = await _person_with_entries_on(databases, FakeSheets())
    entry_id = await add_entry(databases, person.user_id, "Kopi")
    receipt_id = await _attach_receipt(databases, person.user_id, entry_id)
    await _drop_queue(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            delete(attachments).where(attachments.c.attachment_id == receipt_id)
        )
    assert await _queued(databases, person.user_id) is not None


async def test_empty_rows_the_person_deleted_from_catatan_dont_pause_the_sheet(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    person = await _person_with_entries_on(databases, sheets)
    services = services_for(sheets)
    await add_entry(databases, person.user_id, "Kopi")
    await update_sheet(databases.app, services, person.user_id, NOW, render_parts)
    catatan = sheets.sheets[person.sheet_id].tabs[2].tab_id
    sheets.sheets[person.sheet_id].row_counts[catatan] = FIRST_ROW + 1  # just the one entry
    await add_entry(databases, person.user_id, "Teh")
    outcome = await update_sheet(databases.app, services, person.user_id, NOW, render_parts)
    assert outcome == Outcome.WRITTEN


async def test_switched_on_both_tabs_are_copied_in_recorded_and_protected_once(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    person = await _person_with_entries_on(databases, sheets)
    services = services_for(sheets)
    await add_entry(databases, person.user_id, "Kopi")
    outcome = await update_sheet(databases.app, services, person.user_id, NOW, render_parts)
    await add_entry(databases, person.user_id, "Teh")
    await update_sheet(databases.app, services, person.user_id, NOW, render_parts)
    sheet = sheets.sheets[person.sheet_id]
    row = await _connection(databases, person.user_id)
    protections = [str(batch).count("addProtectedRange") for batch in sheet.batches]
    assert outcome == Outcome.WRITTEN
    assert {row["entries_tab_id"], row["monthly_tab_id"]} == {tab.tab_id for tab in sheet.tabs[2:]}
    assert row["entries_written_hash"] is not None
    assert protections == [2, 0]


async def test_only_the_persons_own_entries_in_the_window_are_drawn(databases: Databases) -> None:
    sheets = FakeSheets()
    person = await _person_with_entries_on(databases, sheets)
    await add_entry(databases, person.user_id, "Kopi")
    await add_entry(databases, person.user_id, "Too old", on=date(2024, 12, 31))
    other = await connect_person(databases.owner, sheets)
    await add_entry(databases, other.user_id, "Someone else's")
    seen: list[SheetView] = []

    def render(view: SheetView) -> SheetParts:
        seen.append(view)
        return render_parts(view)

    await update_sheet(databases.app, services_for(sheets), person.user_id, NOW, render)
    entries = seen[-1].entries
    assert entries is not None
    assert [row.name for row in entries.rows] == ["Kopi"]


async def test_with_catatan_off_the_update_copies_no_catatan_tab(databases: Databases) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    await update_sheet(databases.app, services_for(sheets), person.user_id, NOW, render_parts)
    assert len(sheets.sheets[person.sheet_id].tabs) == 2
    assert (await _connection(databases, person.user_id))["entries_tab_id"] is None


async def test_an_entry_keeps_its_source(databases: Databases) -> None:
    person = await connect_person(databases.owner, FakeSheets())
    await add_entry(databases, person.user_id, "Kopi", source=ChatChannel.TELEGRAM)
    async with databases.owner.connect() as connection:
        source = await connection.scalar(
            select(ledger_entries.c.source).where(ledger_entries.c.user_id == person.user_id)
        )
    assert source == ChatChannel.TELEGRAM
