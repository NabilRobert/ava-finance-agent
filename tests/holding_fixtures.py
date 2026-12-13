"""Made-up holdings, prices and opt-in choices, written straight to the tables for the
asset tests. The caller scopes the connection (row-level security) or uses the owner's."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import feature_choices, holding_amounts, holdings, prices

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
