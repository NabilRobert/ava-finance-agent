"""Fills Ava's metadata tables with a seeded synthetic world, hour by hour: requests of
every kind, holdings included (v2), and the price fetches every 6 hours (D53).

Writes go through Ava's own writer (src/ava/metadata/writer.py), so the
generator exercises the same code and checks the real Ava uses. The same
seed always produces the same rows.
"""

import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncEngine

from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.metadata.writer import (
    delete_owner_metadata,
    record_feedback,
    record_requests,
    record_steps,
)
from world.holdings import HOLDING_SHARE, simulate_holding_run
from world.population import Population, build_population
from world.prices import simulate_day_of_fetches, write_fetches
from world.runs import Caller, SimulatedRun, simulate_run
from world.traffic import HOURS_PER_DAY, requests_in_hour

BUSINESS_CONTEXT_SHARE = 0.2  # of requests by someone who belongs to a business
SECONDS_PER_HOUR = 3600


@dataclass(frozen=True)
class WorldPlan:
    start: datetime  # an hour boundary, timezone-aware
    days: int
    seed: int
    user_count: int = 500
    business_count: int = 40
    requests_per_day: int = 3000
    burst_hour: datetime | None = None
    deletions_per_day: int = 1


@dataclass(frozen=True)
class WorldSummary:
    requests: int
    steps: int
    feedback: int
    deletions: int
    price_fetches: int
    # So the BigQuery load can prove its data is synthetic (D29).
    owner_ids: frozenset[uuid.UUID]


@dataclass
class _World:
    """The plan, its population, and who has left so far."""

    plan: WorldPlan
    rng: random.Random
    population: Population
    deleted: set[uuid.UUID] = field(default_factory=set[uuid.UUID])

    def pick_caller(self) -> Caller:
        while True:
            user_id = self.rng.choice(self.population.user_ids)
            if user_id not in self.deleted:
                break
        businesses = self.population.businesses_of(user_id)
        if businesses and self.rng.random() < BUSINESS_CONTEXT_SHARE:
            return Caller(user_id, self.rng.choice(businesses).business_id)
        return Caller(user_id, None)

    def simulate_hour(self, hour_start: datetime) -> list[SimulatedRun]:
        count = requests_in_hour(hour_start, self.plan.requests_per_day, self.plan.burst_hour)
        is_burst = hour_start == self.plan.burst_hour
        runs: list[SimulatedRun] = []
        for _ in range(count):
            started_at = hour_start + timedelta(seconds=self.rng.uniform(0, SECONDS_PER_HOUR))
            caller = self.pick_caller()
            if self.rng.random() < HOLDING_SHARE:
                runs.append(simulate_holding_run(self.rng, caller, started_at))
            else:
                runs.append(simulate_run(self.rng, caller, started_at, is_burst))
        return runs

    def choose_leavers(self) -> list[uuid.UUID]:
        remaining = [user for user in self.population.user_ids if user not in self.deleted]
        leaving = self.rng.sample(remaining, k=min(self.plan.deletions_per_day, len(remaining)))
        self.deleted.update(leaving)
        return leaving


async def _write_hour(engine: AsyncEngine, runs: list[SimulatedRun]) -> None:
    async with engine.begin() as connection:
        await record_requests(connection, [run.request for run in runs])
        await record_steps(connection, [step for run in runs for step in run.steps])
        await record_feedback(connection, [run.feedback for run in runs if run.feedback])


async def _delete_users(engine: AsyncEngine, user_ids: list[uuid.UUID], at: datetime) -> None:
    """People who leave are deleted at the end of the day (A8)."""
    async with engine.begin() as connection:
        for user_id in user_ids:
            owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
            await delete_owner_metadata(connection, owner, at)


async def generate_world(engine: AsyncEngine, plan: WorldPlan) -> WorldSummary:
    """Writes the whole plan; returns how many rows of each kind were written."""
    rng = random.Random(plan.seed)
    world = _World(plan, rng, build_population(rng, plan.user_count, plan.business_count))
    totals = {"requests": 0, "steps": 0, "feedback": 0, "deletions": 0, "price_fetches": 0}
    for day in range(plan.days):
        day_start = plan.start + timedelta(days=day)
        for hour in range(HOURS_PER_DAY):
            runs = world.simulate_hour(day_start + timedelta(hours=hour))
            await _write_hour(engine, runs)
            totals["requests"] += len(runs)
            totals["steps"] += sum(len(run.steps) for run in runs)
            totals["feedback"] += sum(1 for run in runs if run.feedback)
        fetches = simulate_day_of_fetches(rng, day_start)
        await write_fetches(engine, fetches)
        totals["price_fetches"] += len(fetches)
        leavers = world.choose_leavers()
        await _delete_users(engine, leavers, day_start + timedelta(days=1))
        totals["deletions"] += len(leavers)
    return WorldSummary(**totals, owner_ids=world.population.owner_ids())
