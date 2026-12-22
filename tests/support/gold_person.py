"""One person holding 10 grams of priced gold, and the grades an answer of theirs got:
shared by the holdings tests on the agent's tool path and on the router's rows path."""

import uuid
from decimal import Decimal

from sqlalchemy import select

from ava.metadata.tables import grades
from tests.conftest import Databases
from tests.support.ava_client import add_person
from tests.support.holding_fixtures import add_gold, add_price, switch_assets

GOLD_MILLIGRAMS = 10_000  # 10 grams
GOLD_PER_GRAM = Decimal("1500000.4")  # 10 g is Rp15.000.004
GOLD_VALUE = 15_000_004


async def person_with_gold(databases: Databases, is_on: bool = True) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await switch_assets(connection, user_id, is_on=is_on)
        await add_gold(connection, user_id, GOLD_MILLIGRAMS)
        await add_price(connection, "XAU", "IDR", GOLD_PER_GRAM)
    return user_id


async def grades_of(databases: Databases, request_id: str) -> dict[str, bool]:
    async with databases.owner.connect() as connection:
        rows = await connection.execute(
            select(grades.c.grader, grades.c.passed).where(grades.c.request_id == request_id)
        )
    return {str(grader): bool(passed) for grader, passed in rows.all()}
