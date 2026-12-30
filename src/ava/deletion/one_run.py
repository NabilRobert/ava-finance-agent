"""One `ava purge-deletions` at a time (bug 267).

Each daily cap is read once at the start of a run, so two runs at once, cron's and one by
hand, would each delete a whole day's worth. A run therefore holds a Postgres advisory lock
until it ends, and a second one stops at once. The lock belongs to the run's own connection:
if the run dies, Postgres lets it go.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine

# The advisory lock's key: any number no other lock in Yosan uses; this one spells D38, whose
# rule 8 is the daily cap.
DELETIONS_LOCK: Final = 38


class DeletionsRunningError(RuntimeError):
    """Another run holds the lock, so this one deleted nothing."""

    def __init__(self) -> None:
        super().__init__("another purge-deletions run is going: this one deleted nothing")


@asynccontextmanager
async def only_deletions_run(owner_engine: AsyncEngine) -> AsyncGenerator[None]:
    """Holds the lock for as long as the block runs; DeletionsRunningError if it is taken."""
    async with owner_engine.connect() as connection:
        # Autocommit, so the connection waits idle and not inside an open transaction.
        holder = await connection.execution_options(isolation_level="AUTOCOMMIT")
        if not await holder.scalar(select(func.pg_try_advisory_lock(DELETIONS_LOCK))):
            raise DeletionsRunningError
        try:
            yield
        finally:
            await holder.execute(select(func.pg_advisory_unlock(DELETIONS_LOCK)))
