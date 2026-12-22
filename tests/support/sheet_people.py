"""People with a connected Google Sheet, a fake clock and a stand-in render, for the tests of
the sheet's update and queue (src/ava/sheet/update.py, queue.py).

Each person is written straight to the tables through the owner's login: a user with
assets on and a connected sheet in a FakeSheets. The render is a stand-in for
src/ava/sheet/render/, so these tests don't depend on the tabs' layout.
"""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.asset_tables import holding_amounts, holdings
from ava.content.sheet_tables import SheetLanguage, SheetStatus, SheetTheme, sheet_connections
from ava.content.tables import users
from ava.sheet.google_json import Request
from ava.sheet.render import SheetParts
from ava.sheet.render.view import SheetView
from ava.sheet.sealing import seal_sheet_id
from ava.sheet.services import SheetServices
from tests.support.holding_fixtures import switch_assets
from tests.support.sheet_fakes import CONNECTED_TABS, TEMPLATE_ID, FakeSheets

MASTER_KEY = b"q" * 32
ADDED_ON = date(2026, 12, 1)


@dataclass(frozen=True)
class Person:
    user_id: uuid.UUID
    sheet_id: str


class FakeClock:
    """Now, moved on only by `sleep`; past `stop_at`, sleep cancels the loop that called it."""

    def __init__(self, start: datetime, stop_at: datetime | None = None) -> None:
        self.now = start
        self.stop_at = stop_at

    def __call__(self) -> datetime:
        return self.now

    def seconds(self) -> float:
        return self.now.timestamp()

    async def sleep(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)
        if self.stop_at is not None and self.now > self.stop_at:
            raise asyncio.CancelledError


def services_for(sheets: FakeSheets) -> SheetServices:
    if TEMPLATE_ID not in sheets.sheets:
        sheets.add_template()
    return SheetServices(sheets, {SheetTheme.FF4: TEMPLATE_ID}, MASTER_KEY)


def note_render(view: SheetView) -> SheetParts:
    """A request per part holding what the real render draws from, the time on the sheet
    included: the first two tabs', and the Catatan tabs' while they are drawn."""
    names = [holding.name for holding in view.holdings]
    tabs = [view.summary_tab_id, view.holdings_tab_id]
    updated = view.updated_at.isoformat()
    holdings_part: list[Request] = [{"note": [view.worth.net, names, tabs, updated]}]
    entries = view.entries
    if entries is None:
        return SheetParts({"locale": "note"}, holdings_part, [])
    rows = [[row.name, row.amount_minor, row.currency, row.source] for row in entries.rows]
    entry_tabs = [entries.entries_tab_id, entries.monthly_tab_id]
    return SheetParts({"locale": "note"}, holdings_part, [{"entries": [rows, entry_tabs, updated]}])


async def add_savings(
    connection: AsyncConnection, user_id: uuid.UUID, name: str, rupiah: int
) -> uuid.UUID:
    holding_id = uuid.uuid4()
    await connection.execute(
        holdings.insert().values(
            holding_id=holding_id, user_id=user_id, side="owned", kind="savings", name=name,
            unit="IDR", added_on=ADDED_ON, created_at=datetime.now(UTC),
        )
    )  # fmt: skip
    await connection.execute(
        holding_amounts.insert().values(
            amount_id=uuid.uuid4(), holding_id=holding_id, user_id=user_id, on_day=ADDED_ON,
            amount_minor=rupiah, request_id=uuid.uuid4(), created_at=datetime.now(UTC),
        )
    )  # fmt: skip
    return holding_id


async def connect_person(
    owner: AsyncEngine, sheets: FakeSheets, sheet_id: str | None = None
) -> Person:
    """A person with assets on and a connected sheet holding Yosan's two tabs."""
    user_id = uuid.uuid4()
    sheet_id = sheet_id or f"sheet-{user_id.hex}"
    tabs = sheets.add_sheet(sheet_id, tab_titles=CONNECTED_TABS).tabs
    now = datetime.now(UTC)
    async with owner.begin() as connection:
        await connection.execute(users.insert().values(user_id=user_id, created_at=now))
        await switch_assets(connection, user_id, is_on=True)
        sealed = await seal_sheet_id(connection, MASTER_KEY, user_id, sheet_id)
        await connection.execute(
            sheet_connections.insert().values(
                user_id=user_id, sealed_sheet_id=sealed, summary_tab_id=tabs[0].tab_id,
                holdings_tab_id=tabs[1].tab_id, theme=SheetTheme.FF4, language=SheetLanguage.ID,
                status=SheetStatus.CONNECTED, connected_at=now,
            )
        )  # fmt: skip
    return Person(user_id, sheet_id)
