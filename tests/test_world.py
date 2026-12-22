"""The synthetic world: repeatable, the right volume, and a real burst."""

import random
from dataclasses import replace
from datetime import timedelta

from sqlalchemy import func, select

from ava.metadata.tables import price_fetches, requests
from ava.metadata.vocabulary import PriceGroup, RefusalReason, RequestKind, StepKind
from tests.conftest import Databases
from tests.support.factories import T0
from tests.support.worlds import small_world
from world.generate import generate_world
from world.holdings import simulate_holding_run
from world.population import build_population
from world.prices import FETCHES_PER_DAY
from world.runs import Caller, SimulatedRun, simulate_run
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


def _holding_runs(count: int = 2000) -> list[SimulatedRun]:
    """Holding requests by someone who also belongs to a business."""
    population = build_population(random.Random(1), 5, 1)
    caller = Caller(population.user_ids[0], population.businesses[0].business_id)
    rng = random.Random(5)
    return [simulate_holding_run(rng, caller, T0) for _ in range(count)]


def test_holding_requests_are_always_personal() -> None:
    assert {run.request.business_id for run in _holding_runs()} == {None}


def test_holding_requests_meet_both_holding_refusals() -> None:
    reasons = {run.request.refusal_reason for run in _holding_runs()}
    assert {RefusalReason.ASSETS_OFF, RefusalReason.TOO_MANY_HOLDINGS} <= reasons


def test_holding_requests_are_never_refused_as_not_a_member() -> None:
    reasons = {run.request.refusal_reason for run in _holding_runs()}
    assert RefusalReason.NOT_A_MEMBER not in reasons
    assert RefusalReason.MISSING_KEY in reasons  # the other gates still refuse


def _too_many(kind: RequestKind) -> list[SimulatedRun]:
    return [
        run
        for run in _holding_runs()
        if run.request.refusal_reason == RefusalReason.TOO_MANY_HOLDINGS
        and run.request.kind == kind
    ]


def test_too_many_holdings_refuses_a_draft_only_after_reading_it() -> None:
    refused = _too_many(RequestKind.HOLDING_DRAFT)
    assert {tuple(step.step_kind for step in run.steps) for run in refused} == {
        (StepKind.GATE, StepKind.PARSE)
    }


def test_too_many_holdings_refuses_a_confirm_inside_its_store_step() -> None:
    refused = _too_many(RequestKind.HOLDING_CONFIRM)
    assert {tuple(step.step_kind for step in run.steps) for run in refused} == {
        (StepKind.GATE, StepKind.STORE)
    }


def test_holding_requests_are_never_refused_for_transaction_fields() -> None:
    reasons = {run.request.refusal_reason for run in _holding_runs()}
    assert RefusalReason.MISSING_TRANSACTION_FIELDS not in reasons


async def test_the_world_fetches_each_price_group_4_times_a_day(databases: Databases) -> None:
    summary = await generate_world(databases.app, small_world())
    async with databases.owner.connect() as connection:
        per_group = await connection.execute(
            select(price_fetches.c.price_group, func.count()).group_by(price_fetches.c.price_group)
        )
        counts = {PriceGroup(group): count for group, count in per_group.all()}
    assert counts == dict.fromkeys(PriceGroup, FETCHES_PER_DAY)
    assert summary.price_fetches == FETCHES_PER_DAY * len(PriceGroup)
