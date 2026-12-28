"""Whether the page offers Paket (D135): /api/me says so from the day PLANS_START_ON names,
counted in WIB as the operator's days, and never while it is unset. Ava still decides each
person's own day; this only shows or hides the menu item."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from ava.limits.budget import spend_day

from ..conftest import Databases
from ..support.web_harness import ava_http, web_for

PERSON_ID = 4343


async def _plans_flag(databases: Databases, tmp_path: Path, starts_on: date | None) -> bool:
    async with ava_http(databases, tmp_path) as ava, web_for(ava, plans_start_on=starts_on) as web:
        await web.sign_in(PERSON_ID)
        return bool((await web.browser.get("/api/me")).json()["plans"])


TODAY_WIB = spend_day(datetime.now(UTC))


@pytest.mark.parametrize(
    ("starts_on", "is_offered"),
    [(None, False), (TODAY_WIB + timedelta(days=1), False), (TODAY_WIB, True)],
    ids=["unset", "tomorrow", "today"],
)
async def test_paket_is_offered_only_once_plans_start(
    databases: Databases, tmp_path: Path, starts_on: date | None, is_offered: bool
) -> None:
    assert await _plans_flag(databases, tmp_path, starts_on) is is_offered
