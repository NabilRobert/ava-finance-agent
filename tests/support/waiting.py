"""wait_until: waits for something to happen, instead of sleeping a fixed time and hoping.

A fixed sleep is too short on a loaded machine (the test then checks the wrong moment)
and too long everywhere else. This polls a condition and fails, saying what it waited
for, if it isn't true in time. `wait_until_blocked` does the same for the race tests: it
waits until a transaction is really waiting on another's lock in Postgres.
"""

import asyncio
from collections.abc import Callable

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

POLL_SECONDS = 0.005
TIMEOUT_SECONDS = 2.0

# Sessions in this test's database waiting on another's lock: a row lock, or take_turn's
# advisory lock. The test server is shared, so other databases' sessions don't count.
WAITING_SESSIONS = text(
    "SELECT count(*) FROM pg_stat_activity "
    "WHERE datname = current_database() AND cardinality(pg_blocking_pids(pid)) > 0"
)


async def wait_until(
    condition: Callable[[], bool], what: str, timeout_seconds: float = TIMEOUT_SECONDS
) -> None:
    loop = asyncio.get_running_loop()
    give_up_at = loop.time() + timeout_seconds
    while not condition():
        if loop.time() > give_up_at:
            raise AssertionError(f"waited {timeout_seconds} s for {what}, and it never happened")
        await asyncio.sleep(POLL_SECONDS)


async def wait_until_blocked(
    engine: AsyncEngine, what: str, sessions: int = 1, timeout_seconds: float = TIMEOUT_SECONDS
) -> None:
    """Until `sessions` sessions in the engine's database wait on a lock. `engine` must see
    pg_stat_activity's rows (the owner login does)."""
    loop = asyncio.get_running_loop()
    give_up_at = loop.time() + timeout_seconds
    async with engine.connect() as connection:
        # Each poll in its own transaction: Postgres keeps pg_stat_activity as it was at a
        # transaction's first read, so one long transaction would never see the wait.
        watching = await connection.execution_options(isolation_level="AUTOCOMMIT")
        while (await watching.scalar(WAITING_SESSIONS) or 0) < sessions:
            if loop.time() > give_up_at:
                raise AssertionError(
                    f"waited {timeout_seconds} s for {what}, and it never happened"
                )
            await asyncio.sleep(POLL_SECONDS)
