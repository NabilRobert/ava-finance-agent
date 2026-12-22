"""The offline suite's questions about a person's own kind (D61): each synthetic person has
a "Saham" holding of their own kind, and the suite asks its value in three languages, the
figure worked out by Yosan's worth function after seeding."""

import uuid
from datetime import date

from sqlalchemy import func, select

from ava.content.asset_tables import holdings
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from evals.asset_cases import asset_cases
from tests.conftest import Databases
from tests.support.ava_client import add_person
from world.portfolios import (
    STOCKS_KIND,
    Portfolio,
    SeededHolding,
    build_portfolios,
    seed_portfolios,
)


async def test_the_suite_asks_each_persons_own_kind_in_three_languages(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    portfolios = build_portfolios([user_id])
    await seed_portfolios(databases.app, portfolios)
    cases = await asset_cases(databases.app, portfolios, [])
    seeded = next(held for held in portfolios[0].holdings if held.custom_kind == STOCKS_KIND)
    asked = {case.case_id: case.expected_amounts for case in cases if "stocks" in case.case_id}
    assert asked == {
        f"asset-0-{suffix}": (seeded.amounts[0][1],)
        for suffix in ("stocks", "stocks-id", "stocks-ja")
    }


async def test_a_portfolio_with_no_own_kind_is_seeded(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    savings = SeededHolding(
        uuid.uuid4(), HoldingSide.OWNED, HoldingKind.SAVINGS, "Tabungan", "IDR",
        ((date(2026, 9, 1), 1000),),
    )  # fmt: skip
    await seed_portfolios(databases.app, [Portfolio(user_id, (savings,))])
    async with databases.owner.connect() as connection:
        kept = await connection.scalar(select(func.count()).select_from(holdings))
    assert kept == 1
