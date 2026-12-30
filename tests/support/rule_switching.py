"""Switching code rules (D157) in a test's database, and reading the rule an answer stored:
the rule tests' shared helpers."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from ava.ask.rule_switches import switch_by_hand
from ava.metadata.code_rules import CodeRule
from ava.metadata.tables import request_routes

from ..conftest import Databases
from .recipe_people import Answered


async def switch_off(databases: Databases, rule: CodeRule) -> None:
    """As `ava rules off` does it, through Ava's own login."""
    async with databases.app.begin() as connection:
        await switch_by_hand(connection, rule, is_off=True, now=datetime.now(UTC))


async def rule_of(databases: Databases, answered: Answered) -> str | None:
    """The stored rule; None: the model answered."""
    async with databases.owner.connect() as connection:
        request = uuid.UUID(str(answered.final["request_id"]))
        query = select(request_routes.c.rule).where(request_routes.c.request_id == request)
        return await connection.scalar(query)
