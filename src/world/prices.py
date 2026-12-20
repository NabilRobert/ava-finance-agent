"""Simulates the price fetches (D53): each half, currencies and metals, every 6 hours.

Each fetch writes one price_fetches row, as `ava fetch-prices` does
(src/ava/holdings/price_fetch.py): which source served it, whether the backup was needed,
or that both sources failed. The rows say nothing about anyone, so the freshness mart has
something to measure.

The rates are assumptions: the main source usually answers, the backup sometimes steps
in, and now and then both fail, which leaves the last prices standing.
"""

import random
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncEngine

from ava.ids import uuid7
from ava.metadata.tables import SCHEMA_VERSION, price_fetches
from ava.metadata.vocabulary import PriceGroup, PriceSource

FETCH_EVERY = timedelta(hours=6)  # the server's cron (D53)
FETCHES_PER_DAY = 4
CRON_MINUTE = 7  # cron runs at a fixed minute past the hour
MAX_FETCH_SECONDS = 20  # how long a fetch takes, at most, before it writes its row
BACKUP_RATE = 0.08  # the main source failed and the backup answered
FAILURE_RATE = 0.03  # both sources failed
# Each half's main source; the backup is the same for both (price_fetch.py: _log).
MAIN_SOURCE = {
    PriceGroup.CURRENCIES: PriceSource.FRANKFURTER,
    PriceGroup.METALS: PriceSource.GOLDPRICE_DEV,
}
BACKUP_SOURCE = PriceSource.FAWAZAHMED0


@dataclass(frozen=True)
class SimulatedFetch:
    """One half of one fetch: the row Yosan writes, without the bookkeeping."""

    fetch_id: uuid.UUID
    price_group: PriceGroup
    source: PriceSource | None
    used_backup: bool
    worked: bool
    fetched_at: datetime


def _simulate_fetch(rng: random.Random, group: PriceGroup, at: datetime) -> SimulatedFetch:
    roll = rng.random()
    worked = roll >= FAILURE_RATE
    used_backup = worked and roll < FAILURE_RATE + BACKUP_RATE
    source = None
    if worked:
        source = BACKUP_SOURCE if used_backup else MAIN_SOURCE[group]
    fetch_id = uuid7(at, rng.getrandbits(74))
    return SimulatedFetch(fetch_id, group, source, used_backup, worked, at)


def simulate_day_of_fetches(rng: random.Random, day_start: datetime) -> list[SimulatedFetch]:
    """Every half of the day's 4 fetches, in time order."""
    fetches: list[SimulatedFetch] = []
    for fetch_number in range(FETCHES_PER_DAY):
        cron_time = day_start + fetch_number * FETCH_EVERY + timedelta(minutes=CRON_MINUTE)
        for group in PriceGroup:
            at = cron_time + timedelta(seconds=rng.uniform(0, MAX_FETCH_SECONDS))
            fetches.append(_simulate_fetch(rng, group, at))
    return fetches


async def write_fetches(engine: AsyncEngine, fetches: Sequence[SimulatedFetch]) -> None:
    rows = [
        {
            "fetch_id": fetch.fetch_id,
            "price_group": fetch.price_group,
            "source": fetch.source,
            "used_backup": fetch.used_backup,
            "worked": fetch.worked,
            "fetched_at": fetch.fetched_at,
            "schema_version": SCHEMA_VERSION,
            "updated_at": fetch.fetched_at,
        }
        for fetch in fetches
    ]
    async with engine.begin() as connection:
        await connection.execute(price_fetches.insert(), rows)
