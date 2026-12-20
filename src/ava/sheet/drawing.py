"""What a person's tabs are drawn from, read from the database: their holdings and today's
worth (D54) in their home currency and time zone, and their entries while the Catatan tabs
are on (src/ava/sheet/entries_read.py). Used by a queue update
(src/ava/sheet/update.py) and by connecting (src/ava/sheet/connect.py), which fills the new
tabs before it says "Connected", so the template's tabs are never seen as they were copied.

The connection must already be scoped to the person: holdings sit behind row-level security.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import RowMapping, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.sheet_tables import SheetLanguage, SheetTheme
from ava.content.tables import users
from ava.holdings.worth import worth_on
from ava.holdings.worth_store import load_holdings, load_price_book
from ava.sheet.entries_read import read_entries
from ava.sheet.render.view import NOT_COPIED, SheetView


@dataclass(frozen=True)
class SheetSetup:
    """The sheet's own choices and Yosan's tabs in it."""

    language: SheetLanguage
    theme: SheetTheme
    summary_tab_id: int
    holdings_tab_id: int
    # The Catatan and Per bulan tabs, read only while they are on (sheet 2.1). Not copied in
    # yet, they are NOT_COPIED, and the update copies them from the template.
    entries_tab_ids: tuple[int, int] | None = None

    @classmethod
    def of(cls, connection_row: RowMapping) -> "SheetSetup":
        """From a `sheet_connections` row."""
        return cls(
            SheetLanguage(connection_row["language"]),
            SheetTheme(connection_row["theme"]),
            connection_row["summary_tab_id"],
            connection_row["holdings_tab_id"],
        )

    def with_entries(self, connection_row: RowMapping) -> "SheetSetup":
        """The Catatan tabs drawn too: their ids, or NOT_COPIED for one not copied in yet."""
        entries, monthly = connection_row["entries_tab_id"], connection_row["monthly_tab_id"]
        tab_ids = (
            NOT_COPIED if entries is None else entries,
            NOT_COPIED if monthly is None else monthly,
        )
        return replace(self, entries_tab_ids=tab_ids)


async def read_view(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    setup: SheetSetup,
    now: datetime,
) -> SheetView:
    found = await connection.execute(
        select(users.c.home_currency, users.c.time_zone).where(users.c.user_id == user_id)
    )
    person = found.one()
    home = str(person.home_currency)
    owned = await load_holdings(connection, user_id)
    book = await load_price_book(connection, {holding.unit for holding in owned}, home)
    today = now.astimezone(ZoneInfo(person.time_zone)).date()
    entries = None
    if setup.entries_tab_ids is not None:
        entries = await read_entries(connection, user_id, home, today, setup.entries_tab_ids)
    return SheetView(
        language=setup.language,
        theme=setup.theme,
        home=home,
        time_zone=person.time_zone,
        updated_at=now,
        worth=worth_on(owned, book, home, today),
        holdings=owned,
        summary_tab_id=setup.summary_tab_id,
        holdings_tab_id=setup.holdings_tab_id,
        entries=entries,
    )
