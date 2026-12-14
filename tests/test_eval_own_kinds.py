"""The offline suite's questions about a person's own kind (D61): each synthetic person has
a "Saham" holding of their own kind, and the suite asks its value in three languages, the
figure worked out by Yosan's worth function after seeding."""

from evals.asset_cases import asset_cases
from tests.ava_client import add_person
from tests.conftest import Databases
from world.portfolios import STOCKS_KIND, build_portfolios, seed_portfolios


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
