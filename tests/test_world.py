"""The synthetic world: repeatable, the right volume, and a real burst."""

import random
from dataclasses import replace
from datetime import timedelta

from sqlalchemy import func, select

from ava.metadata.tables import requests
from tests.conftest import Databases
from tests.factories import T0
from tests.worlds import small_world
from world.generate import generate_world
from world.population import build_population
from world.runs import Caller, simulate_run
from world.traffic import BURST_MULTIPLIER, HOURLY_SHARE, requests_in_hour


def test_the_daily_curve_adds_up_to_one_day() -> None:
    assert abs(sum(HOURLY_SHARE) - 1) < 1e-9


def test_the_same_seed_simulates_the_same_run() -> None:
    caller = Caller(user_id=build_population(random.Random(1), 5, 1).user_ids[0], business_id=None)
    first = simulate_run(random.Random(9), caller, T0, is_burst=False)
    second = simulate_run(random.Random(9), caller, T0, is_burst=False)
    assert first == second


def test_the_burst_hour_gets_ten_times_an_average_hour() -> None:
    assert requests_in_hour(T0, 2400, burst_hour=T0) == BURST_MULTIPLIER * 100


async def test_the_world_writes_every_request_it_reports(databases: Databases) -> None:
    burst_hour = T0 + timedelta(hours=12)
    plan = replace(small_world(burst_hour=burst_hour), deletions_per_day=0)
    summary = await generate_world(databases.app, plan)
    async with databases.owner.connect() as connection:
        stored = await connection.scalar(select(func.count()).select_from(requests))
        in_burst = await connection.scalar(
            select(func.count())
            .select_from(requests)
            .where(requests.c.started_at >= burst_hour)
            .where(requests.c.started_at < burst_hour + timedelta(hours=1))
        )
    assert stored == summary.requests
    assert in_burst == BURST_MULTIPLIER * plan.requests_per_day // 24
