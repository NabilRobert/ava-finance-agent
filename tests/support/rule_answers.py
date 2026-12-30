"""Code answers stored straight into a test's database, each with its rule, a passed or
failed check and maybe a 👎 (D157): the watch tests' shared helpers. Made-up ids only."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.metadata.code_rules import CodeRule
from ava.metadata.tables import code_rule_switches, feedback, grades, request_routes, requests

START = datetime(2026, 12, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Stored:
    """One answer to store; `down_from`: who gave it a 👎, None: no one. `asked_by`: who asked,
    None: the one who gave the 👎, else someone new."""

    is_failed: bool = False
    down_from: uuid.UUID | None = None
    asked_by: uuid.UUID | None = None


async def store_answers(
    engine: AsyncEngine, rule: CodeRule, answers: list[Stored], first_at: datetime = START
) -> datetime:
    """Stores them a minute apart, in order; the time after the last."""
    at = first_at
    async with engine.begin() as connection:
        for answer in answers:
            request_id = uuid.uuid4()
            asker = answer.asked_by or answer.down_from or uuid.uuid4()
            await connection.execute(
                insert(requests).values(
                    request_id=request_id, user_id=asker, kind="ask", status="succeeded",
                    started_at=at, schema_version=1, updated_at=at,
                )
            )  # fmt: skip
            await connection.execute(
                insert(request_routes).values(request_id=request_id, route="agent", rule=rule)
            )
            await connection.execute(
                insert(grades).values(
                    grade_id=uuid.uuid4(), request_id=request_id, grader="grounded",
                    graded_by="rule", passed=not answer.is_failed, schema_version=1,
                    updated_at=at,
                )
            )  # fmt: skip
            if answer.down_from is not None:
                await connection.execute(
                    insert(feedback).values(
                        request_id=request_id, rating="down", schema_version=1, updated_at=at
                    )
                )
            at += timedelta(minutes=1)
    return at


def fine(count: int) -> list[Stored]:
    return [Stored() for _ in range(count)]


def failed(count: int) -> list[Stored]:
    return [Stored(is_failed=True) for _ in range(count)]


def failed_for(person: uuid.UUID, count: int) -> list[Stored]:
    """`count` failed answers, all to one person's questions."""
    return [Stored(is_failed=True, asked_by=person) for _ in range(count)]


def thumbs_down(people: list[uuid.UUID]) -> list[Stored]:
    return [Stored(down_from=person) for person in people]


async def is_off(engine: AsyncEngine, rule: CodeRule) -> bool:
    async with engine.connect() as connection:
        query = select(code_rule_switches.c.is_off).where(code_rule_switches.c.rule == rule)
        return bool(await connection.scalar(query))
