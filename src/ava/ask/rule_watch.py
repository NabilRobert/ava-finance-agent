"""The watch on code rules (D157): after each code answer and each 👎, the rule's last answers
are counted (ask/rule_signs.py), and a rule with too many bad signs is switched off, its
questions going to the model as before code answered them. The operator hears once.

Each change is one upsert that says whether it changed the row, so two processes reviewing
at once send one alert, not two. A review runs in the background, after the person's answer
is written: a failed one is logged and never touches the answer. Only the operator switches
a rule on again (`ava rules on`), and a guard rail is never switched off: it alerts.
AVA_RULE_WATCH_ON starts the watch; unset, there is no RuleWatch and nothing is reviewed.
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import false
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.ask.rule_signs import Signs, Verdict, signs_of, verdict_of
from ava.metadata.code_rules import CodeRule, SwitchedBy
from ava.metadata.tables import code_rule_switches
from pipeline.alerts import Alerts

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RuleChange:
    """What a review changed: a rule switched off, or an alert sent while it stays on."""

    rule: CodeRule
    verdict: Verdict
    signs: Signs


def change_text(change: RuleChange) -> str:
    """The operator's alert: the rule and the counts only."""
    signs, rule = change.signs, change.rule
    counts = (
        f"{signs.failed_checks} failed checks from {_people(signs.failed_people)} and "
        f"{signs.thumbs_down} 👎 from {_people(signs.people)} in its last {signs.answers} answers"
    )
    if change.verdict == "switch_off":
        return (
            f"⚠️ Yosan switched off the code answer '{rule}': {counts}. Its questions go to "
            f"the model now; the daily budget cap still holds. Back on: `ava rules on {rule}`."
        )
    return (
        f"⚠️ The code answer '{rule}' stays on, but look at it: {counts}. A guard rail never "
        "switches off, nor does a rule for one person's failed checks or for 👎 from fewer "
        "than 3 people."
    )


def _people(count: int) -> str:
    return f"{count} person" if count == 1 else f"{count} people"


def _changed(signs: Signs, is_off: bool, now: datetime) -> dict[str, object]:
    """The row's new values: the alert sent, by the watch, with the counts it saw."""
    changed: dict[str, object] = {
        "is_alerted": True,
        "changed_at": now,
        "changed_by": SwitchedBy.WATCH,
        "answers": signs.answers,
        "failed_checks": signs.failed_checks,
        "thumbs_down": signs.thumbs_down,
        "people": signs.people,
    }
    if is_off:
        changed["is_off"] = True
    return changed


async def review_rule(
    connection: AsyncConnection, rule: CodeRule, now: datetime
) -> RuleChange | None:
    """Counts the rule's signs and records what they call for; the change, if this review
    made one. None: nothing to do, or another review got there first."""
    signs = await signs_of(connection, rule)
    verdict = verdict_of(rule, signs)
    if verdict == "fine":
        return None
    is_off = verdict == "switch_off"
    changed = _changed(signs, is_off, now)
    table = code_rule_switches
    # Off: only from on. An alert: once in this count, and never for a rule already off. Both
    # only in the count the signs were read in: the operator's "on" between the count and this
    # write starts a new one, which these signs say nothing about (bug 256).
    is_on = table.c.is_off == false()
    is_same_count = table.c.counted_from.is_not_distinct_from(signs.counted_from)
    may_change = is_on & is_same_count
    if not is_off:
        may_change = may_change & (table.c.is_alerted == false())
    first_row = {"rule": rule, "is_off": is_off, "counted_from": None, **changed}
    statement = (
        insert(table)
        .values(first_row)
        .on_conflict_do_update(index_elements=[table.c.rule], set_=changed, where=may_change)
        .returning(table.c.rule)
    )
    made = await connection.scalar(statement)
    return None if made is None else RuleChange(rule, verdict, signs)


@dataclass
class RuleWatch:
    alerts: Alerts
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    # Reviews still running, held until done: asyncio keeps only a weak reference to a task.
    running: set[asyncio.Task[None]] = field(default_factory=set[asyncio.Task[None]], init=False)

    def review_soon(self, engine: AsyncEngine, rule: CodeRule | None) -> None:
        """Starts the rule's review in the background; nothing for the model's answers."""
        if rule is None:
            return
        task = asyncio.create_task(self.review(engine, rule))
        self.running.add(task)
        task.add_done_callback(self.running.discard)

    async def review(self, engine: AsyncEngine, rule: CodeRule) -> None:
        """One review and its alert. A failure is logged, never raised: no one waits on it."""
        try:
            async with engine.begin() as connection:
                change = await review_rule(connection, rule, self.clock())
        except (SQLAlchemyError, OSError) as error:
            log.warning("rule_review_failed rule=%s error_type=%s", rule, type(error).__name__)
            return
        if change is None:
            return
        try:
            # Telegram's send blocks; a worker thread keeps the event loop free.
            await asyncio.to_thread(self.alerts.send, change_text(change))
        except Exception as error:  # any failure to alert is logged the same way
            log.warning("rule_alert_not_sent rule=%s error_type=%s", rule, type(error).__name__)
