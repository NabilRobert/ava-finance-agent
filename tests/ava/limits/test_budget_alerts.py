"""The admin's budget alerts (src/ava/limits/budget_alerts.py, D65): at 80% and 100% of the
month, and when the daily slice ran out before 18:00 WIB on each of the last three days."""

import uuid
from datetime import UTC, date, datetime, timedelta

from ava.content.tables import model_spend
from ava.limits.budget_alerts import budget_alerts, month_alert
from ava.metadata.tables import requests

from ...conftest import Databases

BUDGET_USD = 10.0
DOLLAR = 1_000_000
NOW = datetime(2027, 1, 10, 3, tzinfo=UTC)  # 10:00 WIB on Jan 10


async def _refused_for_budget(databases: Databases, at: datetime) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            requests.insert().values(
                request_id=uuid.uuid4(), kind="ask", status="refused",
                refusal_reason="budget_exhausted", started_at=at, schema_version=1, updated_at=at,
            )
        )  # fmt: skip


async def _alerts(databases: Databases) -> list[str]:
    async with databases.owner.connect() as connection:
        return await budget_alerts(connection, BUDGET_USD, NOW)


def test_under_80_percent_sends_nothing() -> None:
    assert month_alert(7 * DOLLAR, BUDGET_USD) is None


def test_80_percent_and_all_of_it_each_get_a_heads_up() -> None:
    assert "80%" in (month_alert(8 * DOLLAR, BUDGET_USD) or "")
    assert "all of this month's $10" in (month_alert(10 * DOLLAR, BUDGET_USD) or "")


async def test_the_month_s_spend_reaches_the_alert(databases: Databases) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            model_spend.insert().values(day=date(2027, 1, 3), spent_microusd=9 * DOLLAR)
        )
    assert any("90%" in text for text in await _alerts(databases))


async def test_three_early_pauses_in_a_row_suggest_raising_the_budget(databases: Databases) -> None:
    for days_back in (1, 2, 3):  # 14:00 WIB each day
        await _refused_for_budget(databases, NOW - timedelta(days=days_back) + timedelta(hours=4))
    assert any("raising AVA_MONTHLY_BUDGET_USD" in text for text in await _alerts(databases))


async def test_a_pause_after_18_00_on_one_of_the_days_isn_t_early(databases: Databases) -> None:
    await _refused_for_budget(databases, NOW - timedelta(days=1) + timedelta(hours=4))
    await _refused_for_budget(databases, NOW - timedelta(days=2) + timedelta(hours=10))  # 20:00 WIB
    await _refused_for_budget(databases, NOW - timedelta(days=3) + timedelta(hours=4))
    assert await _alerts(databases) == []


async def test_two_early_days_aren_t_three(databases: Databases) -> None:
    for days_back in (1, 2):
        await _refused_for_budget(databases, NOW - timedelta(days=days_back) + timedelta(hours=4))
    assert await _alerts(databases) == []
