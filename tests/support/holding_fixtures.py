"""Made-up holdings, prices and opt-in choices, written straight to the tables for the
asset tests. The caller scopes the connection (row-level security) or uses the owner's."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.asset_tables import (
    custom_holding_kinds,
    feature_choices,
    holding_amounts,
    holding_deletions,
    holdings,
    loan_payments,
    prices,
)
from ava.content.tables import ledger_entries
from ava.settings import AvaSettings

NOW = datetime(2026, 12, 13, tzinfo=UTC)


async def add_gold(
    connection: AsyncConnection, user_id: uuid.UUID, milligrams: int, on: date = date(2026, 12, 1)
) -> uuid.UUID:
    holding_id = uuid.uuid4()
    await connection.execute(
        holdings.insert().values(
            holding_id=holding_id,
            user_id=user_id,
            side="owned",
            kind="gold",
            name="emas",
            unit="XAU",
            added_on=on,
            created_at=NOW,
        )
    )
    await connection.execute(
        holding_amounts.insert().values(
            amount_id=uuid.uuid4(),
            holding_id=holding_id,
            user_id=user_id,
            on_day=on,
            amount_minor=milligrams,
            request_id=uuid.uuid4(),
            created_at=NOW,
        )
    )
    return holding_id


async def add_stocks(
    connection: AsyncConnection, user_id: uuid.UUID, rupiah: int, on: date = date(2026, 12, 1)
) -> uuid.UUID:
    """The person's own kind "Saham" (D61) and one holding of it; returns the kind's id."""
    kind_id, holding_id = uuid.uuid4(), uuid.uuid4()
    await connection.execute(
        custom_holding_kinds.insert().values(
            kind_id=kind_id, user_id=user_id, name="Saham", side="owned", colour="teal",
            icon="trending-up", created_at=NOW,
        )
    )  # fmt: skip
    await connection.execute(
        holdings.insert().values(
            holding_id=holding_id, user_id=user_id, side="owned", kind="other", name="BBCA",
            unit="IDR", custom_kind_id=kind_id, added_on=on, created_at=NOW,
        )
    )  # fmt: skip
    await connection.execute(
        holding_amounts.insert().values(
            amount_id=uuid.uuid4(), holding_id=holding_id, user_id=user_id, on_day=on,
            amount_minor=rupiah, request_id=uuid.uuid4(), created_at=NOW,
        )
    )  # fmt: skip
    return kind_id


async def add_loan(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    rupiah: int,
    on: date = date(2026, 12, 1),
    name: str = "motor",
) -> uuid.UUID:
    """A debt typed on a day; NOW is when it was written."""
    holding_id = uuid.uuid4()
    await connection.execute(
        holdings.insert().values(
            holding_id=holding_id, user_id=user_id, side="owed", kind="loan", name=name,
            unit="IDR", added_on=on, created_at=NOW,
        )
    )  # fmt: skip
    await type_amount(connection, user_id, holding_id, rupiah, on)
    return holding_id


async def type_amount(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    holding_id: uuid.UUID,
    rupiah: int,
    on: date,
    at: datetime = NOW,
) -> None:
    await connection.execute(
        holding_amounts.insert().values(
            amount_id=uuid.uuid4(), holding_id=holding_id, user_id=user_id, on_day=on,
            amount_minor=rupiah, request_id=uuid.uuid4(), created_at=at,
        )
    )  # fmt: skip


async def pay_loan(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    holding_id: uuid.UUID,
    rupiah: int,
    on: date,
    at: datetime = NOW + timedelta(hours=1),
) -> uuid.UUID:
    """A spending entry and the payment it makes; returns the entry's id."""
    entry_id = uuid.uuid4()
    await connection.execute(
        ledger_entries.insert().values(
            entry_id=entry_id, user_id=user_id, transaction_name="cicilan motor",
            amount_minor=rupiah, currency="IDR", occurred_on=on,
        )
    )  # fmt: skip
    await connection.execute(
        loan_payments.insert().values(
            entry_id=entry_id, holding_id=holding_id, user_id=user_id, on_day=on,
            amount_minor=rupiah, created_at=at,
        )
    )  # fmt: skip
    return entry_id


async def switch_assets(
    connection: AsyncConnection, user_id: uuid.UUID, is_on: bool, at: datetime = NOW
) -> None:
    await connection.execute(
        feature_choices.insert().values(
            choice_id=uuid.uuid4(),
            user_id=user_id,
            feature="assets",
            is_on=is_on,
            notice_version=1,
            channel="bot",
            chosen_at=at,
        )
    )


async def add_price(
    connection: AsyncConnection, unit: str, home: str, price: Decimal, at: datetime = NOW
) -> None:
    await connection.execute(
        prices.insert().values(
            price_id=uuid.uuid4(),
            unit=unit,
            currency=home,
            price=price,
            source="goldprice_dev",
            fetched_at=at,
        )
    )


class NoAlerts:
    """The owner jobs' admin alerts, dropped."""

    def send(self, text: str) -> None:
        pass


async def deletion_due_in(owner: AsyncEngine, user_id: uuid.UUID, wait: timedelta) -> None:
    """Moves an asked-for holdings deletion so it falls due `wait` from now (past if negative)."""
    async with owner.begin() as connection:
        await connection.execute(
            update(holding_deletions)
            .where(holding_deletions.c.user_id == user_id)
            .values(delete_after=datetime.now(UTC) + wait)
        )


def owner_settings(owner: AsyncEngine, files_dir: Path) -> AvaSettings:
    """What the owner jobs need: the owner's login, the files and the deletion list."""
    owner_url = owner.url.render_as_string(hide_password=False)
    return AvaSettings(
        owner_database_url=owner_url, files_dir=files_dir, deletion_list=files_dir / "deleted.txt"
    )
