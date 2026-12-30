"""Which code rules are off (D157), as each process last read them, and the operator's two
switches.

Every process (the API, the bot, the WhatsApp worker) reads `code_rule_switches` at most
once a minute, so a change reaches all of them within REFRESH_SECONDS. A read that fails
keeps the last state read; with none yet, every rule counts as on: the table can only stop
code answering, never stop a person getting one. An off row is off whatever
AVA_RULE_WATCH_ON says: the setting starts and stops the watch, not the operator's hand.
A guard rail is never off (a CHECK in the table, and here).
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.metadata.code_rules import GUARD_RAILS, CodeRule, SwitchedBy
from ava.metadata.tables import code_rule_switches

REFRESH_SECONDS: Final = 60.0
log = logging.getLogger(__name__)


class GuardRailError(ValueError):
    """The operator asked to switch a guard rail off."""


def guard_rail_text(rule: CodeRule) -> str:
    return f"{rule} is a guard rail: it only alerts and is never switched off"


async def read_rules_off(connection: AsyncConnection) -> frozenset[CodeRule]:
    rows = await connection.scalars(
        select(code_rule_switches.c.rule).where(code_rule_switches.c.is_off.is_(True))
    )
    return frozenset(CodeRule(rule) for rule in rows) - GUARD_RAILS


@dataclass
class SwitchCache:
    """The rules off, read again once REFRESH_SECONDS have passed since the last read."""

    clock: Callable[[], float] = time.monotonic
    # The last state read, and when; None: none read yet.
    known: frozenset[CodeRule] | None = field(default=None, init=False)
    read_at: float | None = field(default=None, init=False)

    async def rules_off(self, engine: AsyncEngine) -> frozenset[CodeRule]:
        now = self.clock()
        if self.known is not None and self.read_at is not None:
            if now - self.read_at < REFRESH_SECONDS:
                return self.known
        try:
            async with engine.connect() as connection:
                self.known = await read_rules_off(connection)
        except (SQLAlchemyError, OSError) as error:
            log.warning("rule_switches_not_read error_type=%s", type(error).__name__)
            return self.known or frozenset()
        self.read_at = now
        return self.known


async def switch_by_hand(
    connection: AsyncConnection, rule: CodeRule, is_off: bool, now: datetime
) -> None:
    """The operator's switch (`ava rules on|off`). On again starts a new count: only answers
    from now are counted, so the same 50 can't switch it straight off again."""
    if is_off and rule in GUARD_RAILS:
        raise GuardRailError(guard_rail_text(rule))
    changed: dict[str, object] = {"is_off": is_off, "changed_at": now}
    changed["changed_by"] = SwitchedBy.OPERATOR
    if not is_off:
        changed |= {"is_alerted": False, "counted_from": now}
    counts = {"answers": 0, "failed_checks": 0, "thumbs_down": 0, "people": 0}
    row = {"rule": rule, "is_alerted": False, "counted_from": now, **counts, **changed}
    await connection.execute(
        insert(code_rule_switches)
        .values(row)
        .on_conflict_do_update(index_elements=[code_rule_switches.c.rule], set_=changed)
    )
