"""Puts the synthetic owners and their entries into Ava's database, for the real runs and the
offline suite (scripts/real_runs.py, src/evals). Seeding twice adds nothing: the ids are
seeded, so a second run finds them already there.
"""

from dataclasses import asdict
from datetime import UTC, datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.content.tables import businesses, ledger_entries, memberships, users
from ava.database.owner_scope import owner_for, scope_to
from world.ledgers import Ledger

TIME_ZONE = "Asia/Jakarta"


async def seed(engine: AsyncEngine, ledgers: list[Ledger]) -> None:
    now = datetime.now(UTC)
    async with engine.begin() as connection:
        for ledger in ledgers:
            person = {"user_id": ledger.user_id, "created_at": now, "time_zone": TIME_ZONE}
            await connection.execute(insert(users).values(**person).on_conflict_do_nothing())
            if ledger.business_id is not None:
                business = {"business_id": ledger.business_id, "created_at": now}
                await connection.execute(
                    insert(businesses).values(**business).on_conflict_do_nothing()
                )
                member = {"user_id": ledger.user_id, "business_id": ledger.business_id}
                await connection.execute(
                    insert(memberships).values(**member, role="owner").on_conflict_do_nothing()
                )
            # Row-level security (D38): Ava's login writes only the owner it's scoped to.
            await scope_to(connection, owner_for(ledger.user_id, ledger.business_id))
            rows = [
                {
                    **asdict(entry),
                    "user_id": None if ledger.business_id else ledger.user_id,
                    "business_id": ledger.business_id,
                }
                for entry in ledger.entries
            ]
            await connection.execute(insert(ledger_entries).on_conflict_do_nothing(), rows)
