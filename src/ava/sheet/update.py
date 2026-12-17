"""One person's sheet update (design, section 3): what the tabs show is read in a transaction
scoped to the person, Google is called outside any transaction, and what Google answered is
recorded in a second one. src/ava/sheet/queue.py runs it for each due row.

Privacy (design, section 4): no sheet id or cell value goes into a log, a span or an error.
Logs and spans name the outcome and Google's error kind only.
"""

import hashlib
import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ColumnElement, String, and_, delete, literal_column, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.sheet_tables import (
    SheetStatus,
    sheet_connections,
    sheet_updates,
)
from ava.metadata.records import Owner
from ava.metadata.vocabulary import Feature, OwnerKind
from ava.owner_scope import scope_to
from ava.sheet.drawing import SheetSetup, read_view
from ava.sheet.due import postpone
from ava.sheet.google import SheetsClient, SheetsError, SheetsErrorKind
from ava.sheet.render.view import SheetView
from ava.sheet.sealing import open_sheet_id
from ava.sheet.services import SheetServices
from ava.sheet.stopped import StoppedSheet, write_stopped_line
from ava.sheet.templates import HOLDINGS_INDEX, SUMMARY_INDEX, copy_tab_at
from ava.telemetry import tracer
from ava.worth_store import is_switched_on

type Render = Callable[[SheetView], list[dict[str, Any]]]

LOST_KINDS = frozenset({SheetsErrorKind.NOT_FOUND, SheetsErrorKind.FORBIDDEN})
# The time on the sheet changes at every run, so the hash is taken of the tabs as drawn at
# this fixed moment: otherwise no write would ever be the same as the last.
HASHED_AT = datetime(2000, 1, 1, tzinfo=UTC)
# The queue row's version: Postgres gives every new version of a row a new xmin, so a row the
# trigger moved during the write isn't deleted with the write that didn't include its change.
ROW_VERSION = literal_column("xmin::text", String)

log = logging.getLogger(__name__)


class Outcome(StrEnum):
    WRITTEN = "written"
    SKIPPED_SAME = "skipped_same"  # the tabs hash as the last write did: nothing sent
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
    written_hash: bytes | None
    template_id: str | None
    queued_version: str | None  # the queue row's xmin when read; None with no row


@dataclass(frozen=True)
class Drawn:
    view: SheetView  # with the tab ids actually used, if one was copied in again
    digest: bytes
    is_new: bool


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
    if not await is_switched_on(connection, user_id, Feature.ASSETS):
        return None  # the sheet needs assets on (D57), and holdings aren't read while off
    view = await read_view(connection, user_id, SheetSetup.of(row), now)
    sheet_id = await open_sheet_id(connection, services.master_key, user_id, row["sealed_sheet_id"])
    queued = select(ROW_VERSION).where(sheet_updates.c.user_id == user_id)
    return Target(
        sheet_id,
        row["connected_at"],
        view,
        row["written_hash"],
        services.templates.get(view.theme),
        await connection.scalar(queued),
    )


async def _restore_tabs(sheets: SheetsClient, target: Target) -> SheetView:
    """The view with a fresh copy of any of Yosan's tabs the person deleted."""
    present = {tab.tab_id for tab in (await sheets.read_spreadsheet(target.sheet_id)).tabs}
    view = target.view
    ours = ((SUMMARY_INDEX, view.summary_tab_id), (HOLDINGS_INDEX, view.holdings_tab_id))
    for index, tab_id in ours:
        if tab_id in present:
            continue
        if target.template_id is None:  # a theme with no template set: Yosan's to fix
            raise SheetsError(SheetsErrorKind.REJECTED, None, None)
        copied = await copy_tab_at(sheets, target.template_id, index, target.sheet_id)
        if index == SUMMARY_INDEX:
            view = replace(view, summary_tab_id=copied.tab_id)
        else:
            view = replace(view, holdings_tab_id=copied.tab_id)
    return view


def tabs_hash(requests: list[dict[str, Any]]) -> bytes:
    canonical = json.dumps(requests, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).digest()


async def _draw_and_write(
    engine: AsyncEngine, sheets: SheetsClient, user_id: uuid.UUID, target: Target, render: Render
) -> Drawn:
    view = await _restore_tabs(sheets, target)
    if view != target.view:
        await _keep_copied_tabs(engine, user_id, target, view)
    digest = tabs_hash(render(replace(view, updated_at=HASHED_AT)))
    # A tab copied in again holds the template's made-up rows: it's rewritten even when the
    # numbers are the same as last time.
    is_copied = view != target.view
    if digest == target.written_hash and not is_copied:
        return Drawn(view, digest, is_new=False)
    await sheets.batch_update(target.sheet_id, render(view))
    return Drawn(view, digest, is_new=True)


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
            .values(summary_tab_id=view.summary_tab_id, holdings_tab_id=view.holdings_tab_id)
        )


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
            summary_tab_id=drawn.view.summary_tab_id,
            holdings_tab_id=drawn.view.holdings_tab_id,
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
    async with engine.begin() as connection:
        await scope_to(connection, _person(user_id), user_id)
        is_connected = await _is_still_connected(connection, user_id, target)
        if drawn.is_new and is_connected:
            await _record_written(connection, user_id, target, drawn, now)
        await _drop_if_unchanged(connection, user_id, target.queued_version)
    if drawn.is_new and not is_connected:
        return await _stop_after_late_write(services.sheets, target, drawn, now)
    return Outcome.WRITTEN if drawn.is_new else Outcome.SKIPPED_SAME


async def _stop_after_late_write(
    sheets: SheetsClient, target: Target, drawn: Drawn, now: datetime
) -> Outcome:
    """Putuskan or Ganti sheet landed while this write was on its way to Google: the
    stopped line they wrote is now under fresh-looking numbers, so it goes on again."""
    view = drawn.view
    tab_ids = (view.summary_tab_id, view.holdings_tab_id)
    stopped = StoppedSheet(target.sheet_id, tab_ids, view.language, view.time_zone)
    await write_stopped_line(sheets, stopped, now)
    return Outcome.GONE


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
