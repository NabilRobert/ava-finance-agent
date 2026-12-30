"""What Yosan costs, said before anyone signs up (D160): /api/me gives the page the price and
the days from Ava's own tables, once plans have a start day, and nothing before."""

from datetime import date
from pathlib import Path

import pytest

from ava.plans.catalog import PLANS, PlanName
from ava.plans.unpaid import FROZEN_FOR, GRACE_DAYS

from ..conftest import Databases
from ..support.web_harness import ava_http, web_for

FAR_AHEAD = date(2099, 1, 1)
LONG_AGO = date(2026, 1, 1)


@pytest.mark.parametrize("starts_on", [LONG_AGO, FAR_AHEAD])
async def test_someone_signed_out_learns_the_price_once_plans_have_a_start_day(
    databases: Databases, tmp_path: Path, starts_on: date
) -> None:
    async with ava_http(databases, tmp_path) as ava, web_for(ava, plans_start_on=starts_on) as web:
        me = (await web.browser.get("/api/me")).json()
    pribadi = PLANS[PlanName.PRIBADI]
    assert me["signed_in"] is False
    assert me["offer"] == {
        "price_minor": pribadi.price_minor,
        "currency": pribadi.currency,
        "extra_days": GRACE_DAYS,
        "frozen_days": FROZEN_FOR.days,
    }


async def test_no_price_is_named_while_plans_have_no_start_day(
    databases: Databases, tmp_path: Path
) -> None:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as web:
        assert (await web.browser.get("/api/me")).json()["offer"] is None
