"""The hard spending cap on paid model calls (N1, D15).

Spend is counted in `model_spend`, a running total per day that holds no
owner, so deleting a person never makes money already spent disappear.
"""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import model_spend
from ava.gates import RefusedError
from ava.metadata.vocabulary import RefusalReason

MICROUSD_PER_USD = 1_000_000


async def spent_microusd(connection: AsyncConnection) -> int:
    # Postgres sums a bigint column into a numeric, which arrives as a Decimal: JSON can't
    # write one, and the suite's summary crashed on it.
    total = await connection.scalar(
        select(func.coalesce(func.sum(model_spend.c.spent_microusd), 0))
    )
    return int(total or 0)


async def ensure_budget(connection: AsyncConnection, cap_usd: float) -> None:
    """Refuses before any model call once the cap is reached."""
    if await spent_microusd(connection) >= cap_usd * MICROUSD_PER_USD:
        raise RefusedError(RefusalReason.BUDGET_EXHAUSTED)


async def add_spend(connection: AsyncConnection, day: date, microusd: int) -> None:
    if microusd <= 0:
        return
    statement = insert(model_spend).values(day=day, spent_microusd=microusd)
    await connection.execute(
        statement.on_conflict_do_update(
            index_elements=[model_spend.c.day],
            set_={
                "spent_microusd": model_spend.c.spent_microusd + statement.excluded.spent_microusd
            },
        )
    )
