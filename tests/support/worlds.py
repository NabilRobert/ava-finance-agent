"""A small synthetic world for tests."""

from datetime import datetime

from tests.support.factories import T0
from world.generate import WorldPlan


def small_world(seed: int = 3, days: int = 1, burst_hour: datetime | None = None) -> WorldPlan:
    """About 120 requests a day among 30 people: big enough for paging, quick to run."""
    return WorldPlan(
        start=T0,
        days=days,
        seed=seed,
        user_count=30,
        business_count=4,
        requests_per_day=120,
        burst_hour=burst_hour,
    )
