"""One `ava-bot tell-terms` run at a time (D106).

Two runs at once would both send to everyone owed the notice. A Postgres advisory lock
can't be held across the run's many HTTP calls, so a run holds a row in
`terms_notice_runs` instead. Taking that row happens under a transaction's advisory lock,
so two runs starting at the same moment can't both find the table empty. Each page the run
asks for renews the row; the run deletes it when it ends. A row nobody renewed for
`RUN_LEASE` belongs to a run that died, and the next run takes over.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.notice_run_tables import terms_notice_runs

# The advisory lock's key: any number no other lock in Yosan uses; this one spells D106.
START_LOCK = 106
# A page of 50 sends takes under a minute, so ten minutes without one means the run died.
RUN_LEASE = timedelta(minutes=10)


async def start_run(connection: AsyncConnection, now: datetime) -> uuid.UUID | None:
    """A new run's id, or None while another run holds the row."""
    await connection.execute(select(func.pg_advisory_xact_lock(START_LOCK)))
    await connection.execute(
        delete(terms_notice_runs).where(terms_notice_runs.c.seen_at < now - RUN_LEASE)
    )
    held = await connection.execute(select(terms_notice_runs.c.run_id).limit(1))
    if held.first() is not None:
        return None
    run_id = uuid.uuid4()
    await connection.execute(
        insert(terms_notice_runs).values(run_id=run_id, started_at=now, seen_at=now)
    )
    return run_id


async def renew_run(connection: AsyncConnection, run_id: uuid.UUID, now: datetime) -> bool:
    """False when the run no longer holds the row (it ended, or it was taken over)."""
    renewed = await connection.execute(
        update(terms_notice_runs).where(terms_notice_runs.c.run_id == run_id).values(seen_at=now)
    )
    return renewed.rowcount > 0


async def end_run(connection: AsyncConnection, run_id: uuid.UUID) -> None:
    await connection.execute(delete(terms_notice_runs).where(terms_notice_runs.c.run_id == run_id))
