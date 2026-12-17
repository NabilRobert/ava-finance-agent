"""What a person's tabs are drawn from, read from the database: their holdings and today's
worth (D54) in their home currency and time zone. Used by a queue update
(src/ava/sheet/update.py) and by connecting (src/ava/sheet/connect.py), which fills the new
tabs before it says "Connected", so the template's tabs are never seen as they were copied.

The connection must already be scoped to the person: holdings sit behind row-level security.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import RowMapping, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.sheet_tables import SheetLanguage, SheetTheme
from ava.content.tables import users
from ava.sheet.render.view import SheetView
from ava.worth import worth_on
from ava.worth_store import load_holdings, load_price_book


@dataclass(frozen=True)
class SheetSetup:
    """The sheet's own choices and Yosan's two tabs in it."""

    language: SheetLanguage
    theme: SheetTheme
    summary_tab_id: int
    holdings_tab_id: int

    @classmethod
    def of(cls, connection_row: RowMapping) -> "SheetSetup":
        """From a `sheet_connections` row."""
        return cls(
            SheetLanguage(connection_row["language"]),
            SheetTheme(connection_row["theme"]),
            connection_row["summary_tab_id"],
            connection_row["holdings_tab_id"],
        )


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
    )
