"""One person's sheet update (design, section 3): what the tabs show is read in a transaction
scoped to the person, Google is called outside any transaction, and what Google answered is
recorded in a second one. src/ava/sheet/queue.py runs it for each due row.

Privacy (design, section 4): no sheet id or cell value goes into a log, a span or an error.
Logs and spans name the outcome and Google's error kind only.
"""

import logging
import uuid
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ColumnElement, String, and_, delete, literal_column, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.sheet_tables import (
    SheetStatus,
    sheet_connections,
    sheet_updates,
)
from ava.database.owner_scope import scope_to
from ava.holdings.worth_store import is_switched_on
from ava.metadata.records import Owner
from ava.metadata.vocabulary import Feature, OwnerKind
from ava.request.gates import is_pending_deletion
from ava.sheet.changed_tabs import Drawn, Render, requests_to_send
from ava.sheet.drawing import SheetSetup, read_view
from ava.sheet.due import postpone
from ava.sheet.google import SheetsClient, SheetsError, SheetsErrorKind
from ava.sheet.render.view import SheetView
from ava.sheet.restored_tabs import restore_tabs
from ava.sheet.sealing import open_sheet_id
from ava.sheet.services import SheetServices
from ava.sheet.stopped import LateStop, late_stopped_sheet, write_stopped_line
from ava.telemetry import tracer

LOST_KINDS = frozenset({SheetsErrorKind.NOT_FOUND, SheetsErrorKind.FORBIDDEN})
# The queue row's version: Postgres gives every new version of a row a new xmin, so a row the
# trigger moved during the write isn't deleted with the write that didn't include its change.
ROW_VERSION = literal_column("xmin::text", String)

log = logging.getLogger(__name__)


class Outcome(StrEnum):
    WRITTEN = "written"
    SKIPPED_SAME = "skipped_same"  # every tab hashes as its last write did: nothing sent
    LOST = "lost"  # Google: not found, or no edit access
    PAUSED = "paused"  # Google refused the request itself: Yosan's own mistake
    RETRY = "retry"  # busy or unavailable: due again later
    GONE = "gone"  # no connected sheet, or assets off: the queue row is dropped
    REPLACED = "replaced"  # the old sheet refused after "Ganti sheet": the new one is kept


@dataclass(frozen=True)
class Target:
    """What one update needs, read in the person's scope."""

    sheet_id: str
    # Which connection was read: "Ganti sheet" during the write replaces the row, and what
    # the old sheet's write found mustn't be recorded on the new one.
    connected_at: datetime
    view: SheetView
    written_hash: bytes | None  # Ringkasan and Aset & Hutang's last write
    entries_written_hash: bytes | None  # Catatan and Per bulan's
    template_id: str | None
    queued_version: str | None  # the queue row's xmin when read; None with no row


def _person(user_id: uuid.UUID) -> Owner:
    return Owner(kind=OwnerKind.USER, owner_id=user_id)


async def _read_target(
    connection: AsyncConnection, services: SheetServices, user_id: uuid.UUID, now: datetime
) -> Target | None:
    found = await connection.execute(
        select(sheet_connections).where(sheet_connections.c.user_id == user_id)
    )
    row = found.mappings().first()
    if row is None or row["status"] != SheetStatus.CONNECTED:
        return None
    if await is_pending_deletion(connection, user_id):
        return None  # nothing of theirs goes to Google in the grace period; undoing re-queues
    if not await is_switched_on(connection, user_id, Feature.ASSETS):
        return None  # the sheet needs assets on (D57), and holdings aren't read while off
    setup = SheetSetup.of(row)
    if await is_switched_on(connection, user_id, Feature.GOOGLE_SHEET_ENTRIES):
        setup = setup.with_entries(row)
    view = await read_view(connection, user_id, setup, now)
    sheet_id = await open_sheet_id(connection, services.master_key, user_id, row["sealed_sheet_id"])
    queued = select(ROW_VERSION).where(sheet_updates.c.user_id == user_id)
    return Target(
        sheet_id,
        row["connected_at"],
        view,
        row["written_hash"],
        row["entries_written_hash"],
        services.templates.get(view.theme),
        await connection.scalar(queued),
    )


async def _draw_and_write(
    engine: AsyncEngine, sheets: SheetsClient, user_id: uuid.UUID, target: Target, render: Render
) -> Drawn:
    restored = await restore_tabs(sheets, target.sheet_id, target.template_id, target.view)
    if restored.any_copied:
        await _keep_copied_tabs(engine, user_id, target, restored.view)
    written = (target.written_hash, target.entries_written_hash)
    drawn, requests = requests_to_send(written, restored, render)
    if requests:
        await sheets.batch_update(target.sheet_id, requests)
    return drawn


async def _keep_copied_tabs(
    engine: AsyncEngine, user_id: uuid.UUID, target: Target, view: SheetView
) -> None:
    """A tab copied in again is recorded before the write, so a write that then fails leaves
    no stray copy: the retry finds this one instead of copying another."""
    async with engine.begin() as connection:
        await scope_to(connection, _person(user_id), user_id)
        await connection.execute(
            update(sheet_connections)
            .where(_same_connection(user_id, target.connected_at))
            .values(**_tab_ids(view))
        )


def _tab_ids(view: SheetView) -> dict[str, int]:
    """Yosan's tab ids to record: the Catatan tabs' only while they are drawn."""
    ids = {"summary_tab_id": view.summary_tab_id, "holdings_tab_id": view.holdings_tab_id}
    if view.entries is not None:
        ids["entries_tab_id"] = view.entries.entries_tab_id
        ids["monthly_tab_id"] = view.entries.monthly_tab_id
    return ids


async def _drop_from_queue(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    await connection.execute(delete(sheet_updates).where(sheet_updates.c.user_id == user_id))


async def _drop_if_unchanged(
    connection: AsyncConnection, user_id: uuid.UUID, version: str | None
) -> None:
    """Done with the row as it was read; a change since then keeps it due."""
    if version is None:
        return  # no row when read: one there now is a change made during the write
    await connection.execute(
        delete(sheet_updates).where(sheet_updates.c.user_id == user_id, ROW_VERSION == version)
    )


async def _is_still_connected(
    connection: AsyncConnection, user_id: uuid.UUID, target: Target
) -> bool:
    found = await connection.scalar(
        select(sheet_connections.c.user_id).where(_same_connection(user_id, target.connected_at))
    )
    return found is not None


def _same_connection(user_id: uuid.UUID, connected_at: datetime) -> ColumnElement[bool]:
    """The person's connection, unless it was replaced since `connected_at` was read."""
    return and_(
        sheet_connections.c.user_id == user_id, sheet_connections.c.connected_at == connected_at
    )


async def _record_written(
    connection: AsyncConnection, user_id: uuid.UUID, target: Target, drawn: Drawn, now: datetime
) -> None:
    await connection.execute(
        update(sheet_connections)
        .where(_same_connection(user_id, target.connected_at))
        .values(
            written_at=now,
            written_hash=drawn.digest,
            **(
                {}
                if drawn.entries_digest is None
                else {"entries_written_hash": drawn.entries_digest}
            ),
            **_tab_ids(drawn.view),
        )
    )


async def _stop(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    target: Target,
    now: datetime,
    error: SheetsError,
) -> Outcome:
    if error.kind in LOST_KINDS:
        values = {"status": SheetStatus.LOST, "lost_reason": str(error.kind), "lost_at": now}
        outcome = Outcome.LOST
    else:
        log.error("sheet update refused: request %s, %s", error.failing_request, error.kind)
        values = {"status": SheetStatus.PAUSED}
        outcome = Outcome.PAUSED
    stopped = await connection.execute(
        update(sheet_connections)
        .where(_same_connection(user_id, target.connected_at))
        .values(**values)
    )
    if stopped.rowcount == 0:
        return Outcome.REPLACED  # the queue row is the new sheet's first write: kept
    await _drop_from_queue(connection, user_id)
    return outcome


async def _record_refusal(
    engine: AsyncEngine, user_id: uuid.UUID, target: Target, now: datetime, error: SheetsError
) -> Outcome:
    async with engine.begin() as connection:
        await scope_to(connection, _person(user_id), user_id)
        if error.kind in (SheetsErrorKind.BUSY, SheetsErrorKind.UNAVAILABLE):
            if not await _is_still_connected(connection, user_id, target):
                return Outcome.REPLACED  # the old sheet's failure isn't the new sheet's
            await postpone(connection, user_id, now, str(error.kind))
            return Outcome.RETRY
        return await _stop(connection, user_id, target, now, error)


async def _update(
    engine: AsyncEngine, services: SheetServices, user_id: uuid.UUID, now: datetime, render: Render
) -> Outcome:
    async with engine.begin() as connection:
        await scope_to(connection, _person(user_id), user_id)
        target = await _read_target(connection, services, user_id, now)
        if target is None:
            await _drop_from_queue(connection, user_id)
            return Outcome.GONE
    try:
        drawn = await _draw_and_write(engine, services.sheets, user_id, target, render)
    except SheetsError as error:
        return await _record_refusal(engine, user_id, target, now, error)
    late = await _record_after_write(engine, user_id, target, drawn, now)
    if late is not None:
        return await _stop_after_late_write(services.sheets, target, drawn, late, now)
    return Outcome.WRITTEN if drawn.is_new else Outcome.SKIPPED_SAME


async def _record_after_write(
    engine: AsyncEngine, user_id: uuid.UUID, target: Target, drawn: Drawn, now: datetime
) -> LateStop | None:
    """The write recorded, unless what it wrote was switched off meanwhile. Catatan off
    keeps the connection, so its tabs' hash isn't recorded: the next switch on rewrites
    them."""
    async with engine.begin() as connection:
        await scope_to(connection, _person(user_id), user_id)
        is_connected = await _is_still_connected(connection, user_id, target)
        entries_ended = drawn.are_entries_sent and not await is_switched_on(
            connection, user_id, Feature.GOOGLE_SHEET_ENTRIES
        )
        recorded = replace(drawn, entries_digest=None) if entries_ended else drawn
        if drawn.is_new and is_connected:
            await _record_written(connection, user_id, target, recorded, now)
        await _drop_if_unchanged(connection, user_id, target.queued_version)
    if not drawn.is_new:
        return None
    if not is_connected:
        return LateStop.SHEET
    return LateStop.ENTRIES if entries_ended else None


async def _stop_after_late_write(
    sheets: SheetsClient, target: Target, drawn: Drawn, late: LateStop, now: datetime
) -> Outcome:
    """The stopped line written by Putuskan, Ganti sheet or Catatan off is now under
    fresh-looking rows, so it goes on again. Catatan off leaves the sheet connected."""
    stopped = late_stopped_sheet(target.sheet_id, drawn.view, late)
    await write_stopped_line(sheets, stopped, now)
    return Outcome.WRITTEN if stopped.is_entries_only else Outcome.GONE


async def update_sheet(
    engine: AsyncEngine, services: SheetServices, user_id: uuid.UUID, now: datetime, render: Render
) -> Outcome:
    """One person's sheet brought up to date, or the reason it wasn't."""
    with tracer.start_as_current_span(
        "sheet.update", record_exception=False, set_status_on_exception=False
    ) as span:
        outcome = await _update(engine, services, user_id, now, render)
        span.set_attribute("sheet.outcome", str(outcome))
        return outcome
