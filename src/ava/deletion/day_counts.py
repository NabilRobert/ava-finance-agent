"""How many deletions the day has had, for the two daily caps.

People's own deletions have a promised time (owners.py) and share a cap with the holdings
someone asked to delete. Accounts deleted for not paying (D160) have a cap of their own
(unpaid_job.py), kept as a number per day and nobody's id, and never use up the first one: they
must not delay anyone who asked to leave.
"""

from datetime import date, datetime, time

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.unpaid_tables import unpaid_deletion_counts
from ava.metadata.tables import deletions


async def deleted_as_asked_today(connection: AsyncConnection, now: datetime) -> int:
    """People and businesses deleted today, but for the unpaid accounts."""
    start_of_day = datetime.combine(now.date(), time.min, tzinfo=now.tzinfo)
    deleted = await connection.scalar(
        select(func.count()).select_from(deletions).where(deletions.c.deleted_at >= start_of_day)
    )
    return (deleted or 0) - await unpaid_deleted_on(connection, now.date())


async def unpaid_deleted_on(connection: AsyncConnection, day: date) -> int:
    """`day` is UTC's, as for the other caps."""
    deleted = await connection.scalar(
        select(unpaid_deletion_counts.c.deleted).where(unpaid_deletion_counts.c.day == day)
    )
    return deleted or 0


async def count_unpaid_deletion(connection: AsyncConnection, day: date) -> None:
    """One more on `day`, in the transaction that deletes the account."""
    counted = insert(unpaid_deletion_counts).values(day=day, deleted=1)
    await connection.execute(
        counted.on_conflict_do_update(
            index_elements=[unpaid_deletion_counts.c.day],
            set_={"deleted": unpaid_deletion_counts.c.deleted + 1},
        )
    )
