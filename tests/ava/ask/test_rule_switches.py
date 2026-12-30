"""Which code rules are off (D157): each process reads the switches at most once a minute,
keeps the last state when a read fails, and with none known treats every rule as on. The
operator switches by hand; a guard rail never goes off. Made-up rules and times only."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from ava.ask.rule_switches import REFRESH_SECONDS, GuardRailError, SwitchCache, switch_by_hand
from ava.metadata.code_rules import CodeRule
from ava.metadata.tables import code_rule_switches

from ...conftest import Databases
from ...support.rule_switching import switch_off

NOW = datetime(2026, 12, 30, tzinfo=UTC)
NO_DATABASE = "postgresql+asyncpg://nobody@127.0.0.1:1/none"  # nothing listens on port 1


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


async def test_with_no_row_every_rule_is_on(databases: Databases) -> None:
    assert await SwitchCache().rules_off(databases.app) == frozenset()


async def test_a_rule_switched_off_by_hand_is_read_as_off(databases: Databases) -> None:
    await switch_off(databases, CodeRule.WHERE_WENT)

    assert await SwitchCache().rules_off(databases.app) == {CodeRule.WHERE_WENT}


async def test_the_switches_are_read_again_only_after_a_minute(databases: Databases) -> None:
    clock = FakeClock()
    cache = SwitchCache(clock)
    await cache.rules_off(databases.app)
    await switch_off(databases, CodeRule.WHERE_WENT)

    clock.now = REFRESH_SECONDS - 1
    early = await cache.rules_off(databases.app)
    clock.now = REFRESH_SECONDS
    late = await cache.rules_off(databases.app)

    assert (early, late) == (frozenset(), {CodeRule.WHERE_WENT})


async def test_a_failed_read_keeps_the_last_state(databases: Databases) -> None:
    clock = FakeClock()
    cache = SwitchCache(clock)
    await switch_off(databases, CodeRule.WHERE_WENT)
    await cache.rules_off(databases.app)
    unreachable = create_async_engine(NO_DATABASE)

    clock.now = REFRESH_SECONDS
    try:
        kept = await cache.rules_off(unreachable)
    finally:
        await unreachable.dispose()

    assert kept == {CodeRule.WHERE_WENT}


async def test_a_failed_first_read_treats_every_rule_as_on() -> None:
    unreachable = create_async_engine(NO_DATABASE)
    try:
        assert await SwitchCache().rules_off(unreachable) == frozenset()
    finally:
        await unreachable.dispose()


async def test_the_operator_cannot_switch_a_guard_rail_off(databases: Databases) -> None:
    async with databases.app.begin() as connection:
        with pytest.raises(GuardRailError, match="secrets is a guard rail"):
            await switch_by_hand(connection, CodeRule.SECRETS, is_off=True, now=NOW)


async def test_the_table_refuses_a_guard_rail_switched_off(databases: Databases) -> None:
    row = {
        "rule": "advice", "is_off": True, "is_alerted": False, "changed_at": NOW,
        "changed_by": "operator", "answers": 0, "failed_checks": 0, "thumbs_down": 0,
        "people": 0,
    }  # fmt: skip
    with pytest.raises(IntegrityError, match="guard_rails_stay_on"):
        async with databases.app.begin() as connection:
            await connection.execute(insert(code_rule_switches).values(row))


async def test_switched_on_again_the_count_starts_from_then(databases: Databases) -> None:
    await switch_off(databases, CodeRule.HOLDINGS)
    async with databases.app.begin() as connection:
        await switch_by_hand(connection, CodeRule.HOLDINGS, is_off=False, now=NOW)
        row = (await connection.execute(select(code_rule_switches))).one()

    assert (row.is_off, row.is_alerted, row.counted_from) == (False, False, NOW)
