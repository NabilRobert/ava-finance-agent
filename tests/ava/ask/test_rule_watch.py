"""The watch on code rules (D157): 3 failed checks in a rule's last 50 answers switch it off,
whoever asked; 5 👎 from at least 3 people switch it off, and from fewer, one alert. A guard
rail only alerts. Switched back on, a rule counts only the answers after. Made-up answers."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from ava.ask import rule_watch
from ava.ask.rule_signs import Signs
from ava.ask.rule_switches import switch_by_hand
from ava.ask.rule_watch import RuleWatch, review_rule
from ava.metadata.code_rules import CodeRule

from ...conftest import Databases
from ...support.rule_answers import (
    failed,
    failed_for,
    fine,
    is_off,
    store_answers,
    thumbs_down,
)

RULE = CodeRule.RECIPE_TOTAL
NOW = datetime(2026, 12, 30, tzinfo=UTC)
LAST = 50  # the answers looked at, as D157 says: the code's WINDOW must match
NO_DATABASE = "postgresql+asyncpg://nobody@127.0.0.1:1/none"  # nothing listens on port 1


class KeptAlerts:
    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, text: str) -> None:
        self.sent.append(text)


async def _review(databases: Databases, rule: CodeRule = RULE) -> list[str]:
    alerts = KeptAlerts()
    await RuleWatch(alerts).review(databases.app, rule)
    return alerts.sent


async def test_three_failed_checks_in_the_last_fifty_switch_a_rule_off(
    databases: Databases,
) -> None:
    await store_answers(databases.app, RULE, [*fine(10), *failed(3)])

    sent = await _review(databases)

    assert await is_off(databases.app, RULE)
    assert len(sent) == 1
    assert "switched off the code answer 'recipe_total'" in sent[0]
    assert "3 failed checks" in sent[0]


async def test_two_failed_checks_leave_a_rule_on_and_quiet(databases: Databases) -> None:
    await store_answers(databases.app, RULE, [*fine(10), *failed(2)])

    assert (await _review(databases), await is_off(databases.app, RULE)) == ([], False)


async def test_failed_checks_before_the_last_fifty_are_not_counted(databases: Databases) -> None:
    await store_answers(databases.app, RULE, [*failed(3), *fine(LAST)])

    assert (await _review(databases), await is_off(databases.app, RULE)) == ([], False)


async def test_one_person_s_failed_checks_alert_once_and_leave_a_rule_on(
    databases: Databases,
) -> None:
    """An answer repeats the person's own entry names (bug 255)."""
    await store_answers(databases.app, RULE, failed_for(uuid.uuid4(), 5))

    first, second = await _review(databases), await _review(databases)

    assert not await is_off(databases.app, RULE)
    assert len(first) == 1 and "5 failed checks from 1 person" in first[0]
    assert second == []


async def test_failed_checks_from_two_people_switch_a_rule_off(databases: Databases) -> None:
    two = [*failed_for(uuid.uuid4(), 2), *failed_for(uuid.uuid4(), 1)]
    await store_answers(databases.app, RULE, two)

    await _review(databases)

    assert await is_off(databases.app, RULE)


async def test_another_rule_s_failed_checks_are_not_counted(databases: Databases) -> None:
    await store_answers(databases.app, CodeRule.RECIPE_COUNT, failed(3))

    assert (await _review(databases), await is_off(databases.app, RULE)) == ([], False)


async def test_five_thumbs_down_from_three_people_switch_a_rule_off(databases: Databases) -> None:
    one, two, three = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await store_answers(databases.app, RULE, thumbs_down([one, one, two, two, three]))

    sent = await _review(databases)

    assert await is_off(databases.app, RULE)
    assert "5 👎 from 3 people" in sent[0]


async def test_five_thumbs_down_from_two_people_alert_once_and_leave_it_on(
    databases: Databases,
) -> None:
    one, two = uuid.uuid4(), uuid.uuid4()
    await store_answers(databases.app, RULE, thumbs_down([one, one, one, two, two]))

    first, again = await _review(databases), await _review(databases)

    assert not await is_off(databases.app, RULE)
    assert len(first) == 1 and "stays on" in first[0]
    assert again == []  # one alert for this count, not one per review


async def test_four_thumbs_down_are_no_sign(databases: Databases) -> None:
    people = [uuid.uuid4() for _ in range(4)]
    await store_answers(databases.app, RULE, thumbs_down(people))

    assert (await _review(databases), await is_off(databases.app, RULE)) == ([], False)


async def test_a_guard_rail_alerts_and_never_switches_off(databases: Databases) -> None:
    await store_answers(databases.app, CodeRule.SECRETS, failed(3))

    sent = await _review(databases, CodeRule.SECRETS)

    assert not await is_off(databases.app, CodeRule.SECRETS)
    assert len(sent) == 1 and "A guard rail never switches off" in sent[0]


async def test_a_rule_already_off_sends_no_second_alert(databases: Databases) -> None:
    await store_answers(databases.app, RULE, failed(3))
    await _review(databases)

    assert await _review(databases) == []


async def test_switched_on_again_a_rule_counts_only_the_answers_after(
    databases: Databases,
) -> None:
    after = await store_answers(databases.app, RULE, failed(3))
    await _review(databases)
    async with databases.app.begin() as connection:
        await switch_by_hand(connection, RULE, is_off=False, now=after)

    quiet = await _review(databases)
    await store_answers(databases.app, RULE, failed(3), first_at=after + timedelta(minutes=1))
    again = await _review(databases)

    assert quiet == []
    assert len(again) == 1 and await is_off(databases.app, RULE)


async def test_the_operator_s_on_holds_against_a_review_of_the_count_before(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The operator's "on" lands between a review's count and its write (bug 256)."""
    after = await store_answers(databases.app, RULE, failed(3))
    await _review(databases)
    counted = rule_watch.signs_of

    async def count_then_switched_on(connection: AsyncConnection, rule: CodeRule) -> Signs:
        signs = await counted(connection, rule)
        async with databases.app.begin() as operator:
            await switch_by_hand(operator, RULE, is_off=False, now=after)
        return signs

    monkeypatch.setattr(rule_watch, "signs_of", count_then_switched_on)
    sent = await _review(databases)

    assert sent == []
    assert not await is_off(databases.app, RULE)


async def test_two_reviews_at_once_send_one_alert(databases: Databases) -> None:
    await store_answers(databases.app, RULE, failed(3))
    alerts = KeptAlerts()
    watch = RuleWatch(alerts)

    await asyncio.gather(watch.review(databases.app, RULE), watch.review(databases.app, RULE))

    assert len(alerts.sent) == 1


async def test_the_upsert_says_whether_this_review_changed_the_row(databases: Databases) -> None:
    await store_answers(databases.app, RULE, failed(3))
    async with databases.app.begin() as connection:
        first = await review_rule(connection, RULE, NOW)
        second = await review_rule(connection, RULE, NOW)

    assert (first is not None, second) == (True, None)


async def test_the_alert_holds_the_rule_and_counts_only(databases: Databases) -> None:
    person = uuid.uuid4()
    await store_answers(databases.app, RULE, [*failed(3), *thumbs_down([person])])

    sent = await _review(databases)

    assert str(person) not in sent[0]
    assert sent[0] == (
        "⚠️ Yosan switched off the code answer 'recipe_total': 3 failed checks from 3 people "
        "and 1 👎 from 1 person in its last 4 answers. Its questions go to the model now; the "
        "daily budget cap still holds. Back on: `ava rules on recipe_total`."
    )


class BrokenAlerts:
    def send(self, text: str) -> None:
        raise ConnectionError(f"Telegram is down: {len(text)} characters not sent")


async def test_a_review_that_cannot_reach_the_database_raises_nothing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    unreachable = create_async_engine(NO_DATABASE)
    try:
        await RuleWatch(KeptAlerts()).review(unreachable, RULE)
    finally:
        await unreachable.dispose()

    assert "rule_review_failed rule=recipe_total" in caplog.text


async def test_an_alert_that_fails_to_send_raises_nothing(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    await store_answers(databases.app, RULE, failed(3))

    await RuleWatch(BrokenAlerts()).review(databases.app, RULE)

    assert await is_off(databases.app, RULE)
    assert "rule_alert_not_sent rule=recipe_total error_type=ConnectionError" in caplog.text
