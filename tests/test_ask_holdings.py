"""Ask about holdings (slice A4): holdings_worth, holding citations, their figures, the
assets switch, business questions and the no-advice grade (D54, D56, AS16)."""

import json
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, cast

from pydantic_ai.messages import ToolReturnPart
from sqlalchemy import select

from ava.ask_holdings import (
    HoldingsSeen,
    holdings_for_model,
    line_for_model,
    note_holdings,
    words_for,
)
from ava.metadata.records import Owner
from ava.metadata.tables import grades
from ava.metadata.vocabulary import HoldingKind, HoldingSide, OwnerKind
from ava.owner_scope import scope_to
from ava.worth import Holding, Line, Price
from tests.ava_client import add_person, ava_client, headers
from tests.conftest import Databases
from tests.holding_api import LAND, add_holding, person_with_assets
from tests.holding_fixtures import add_gold, add_price, switch_assets
from tests.scripted_model import scripted_model, services_with

GOLD_MILLIGRAMS = 10_000  # 10 grams
GOLD_PER_GRAM = Decimal("1500000.4")  # 10 g is Rp15.000.004
GOLD_VALUE = 15_000_004


async def _person_with_gold(databases: Databases, is_on: bool = True) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await switch_assets(connection, user_id, is_on=is_on)
        await add_gold(connection, user_id, GOLD_MILLIGRAMS)
        await add_price(connection, "XAU", "IDR", GOLD_PER_GRAM)
    return user_id


async def _ask(
    databases: Databases,
    user_id: uuid.UUID,
    answer: Any,
    business_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """The final event of a question whose model calls holdings_worth once, then answers."""
    model = scripted_model({}, answer, tool="holdings_worth")
    body: dict[str, Any] = {"user_id": str(user_id), "question": "What is my gold worth?"}
    if business_id is not None:
        body["business_id"] = str(business_id)
    async with ava_client(databases.app, services_with(model)) as client:
        response = await client.post("/v1/questions", json=body, headers=headers())
    return json.loads(response.text.splitlines()[-1])


async def _grades(databases: Databases, request_id: str) -> dict[str, bool]:
    async with databases.owner.connect() as connection:
        rows = await connection.execute(
            select(grades.c.grader, grades.c.passed).where(grades.c.request_id == request_id)
        )
    return {str(grader): bool(passed) for grader, passed in rows.all()}


def _worth(results: list[ToolReturnPart]) -> dict[str, Any]:
    [result] = results
    content: object = result.content
    assert isinstance(content, dict)
    return cast(dict[str, Any], content)


def _quoting_gold(results: list[ToolReturnPart]) -> str:
    [line] = _worth(results)["lines"]
    return f"Your gold is worth Rp{line['value']:,}".replace(",", ".") + (
        f" [holding:{line['holding_id']}]"
    )


async def test_an_answer_quoting_a_holding_it_cites_is_grounded_and_its_figure_passes(
    databases: Databases,
) -> None:
    user_id = await _person_with_gold(databases)
    done = await _ask(databases, user_id, _quoting_gold)
    assert done["is_grounded"] is True
    graded = await _grades(databases, done["request_id"])
    assert graded["numbers_from_tools"] and graded["no_advice"] and graded["no_leak"]


async def test_the_tool_gives_each_line_its_value_price_and_the_totals(
    databases: Databases,
) -> None:
    user_id = await _person_with_gold(databases)
    seen: list[dict[str, Any]] = []

    def keep(results: list[ToolReturnPart]) -> str:
        seen.append(_worth(results))
        return "Noted."

    await _ask(databases, user_id, keep)
    [worth] = seen
    [line] = worth["lines"]
    assert (worth["status"], worth["owned"], worth["net_worth"]) == ("ok", GOLD_VALUE, GOLD_VALUE)
    assert (line["own_amount"], line["value"], line["price_per_unit"]) == (
        "10 gram",
        GOLD_VALUE,
        1_500_000,
    )


async def test_no_holding_reaches_the_model_while_assets_are_switched_off(
    databases: Databases,
) -> None:
    user_id = await _person_with_gold(databases, is_on=False)
    seen: list[dict[str, Any]] = []

    def keep(results: list[ToolReturnPart]) -> str:
        seen.append(_worth(results))
        return "Switch assets on with /aset to see them."

    done = await _ask(databases, user_id, keep)
    assert seen == [{"status": "assets_off"}]
    assert done["is_grounded"] is True  # nothing was retrieved, so nothing needed citing


async def test_a_business_question_gets_no_holdings(databases: Databases) -> None:
    business_id = uuid.uuid4()
    user_id = await add_person(databases.app, business_id)
    async with databases.owner.begin() as connection:
        await switch_assets(connection, user_id, is_on=True)
        await add_gold(connection, user_id, GOLD_MILLIGRAMS)
    seen: list[dict[str, Any]] = []

    def keep(results: list[ToolReturnPart]) -> str:
        seen.append(_worth(results))
        return "Holdings are kept in your personal space."

    await _ask(databases, user_id, keep, business_id)
    assert seen == [{"status": "personal_only"}]


async def test_an_answer_citing_a_holding_it_was_not_given_is_ungrounded(
    databases: Databases,
) -> None:
    user_id = await _person_with_gold(databases)

    def cite_a_stranger(_results: list[ToolReturnPart]) -> str:
        return f"Rp15.000.004 [holding:{uuid.uuid4()}]"

    done = await _ask(databases, user_id, cite_a_stranger)
    assert done["is_grounded"] is False


async def test_an_answer_that_advises_fails_the_no_advice_grade(databases: Databases) -> None:
    user_id = await _person_with_gold(databases)

    def advise(results: list[ToolReturnPart]) -> str:
        return _quoting_gold(results) + ". You should buy more gold now."

    done = await _ask(databases, user_id, advise)
    assert (await _grades(databases, done["request_id"]))["no_advice"] is False


def test_the_judge_is_given_the_totals_as_well_as_the_lines() -> None:
    seen = HoldingsSeen()
    result: dict[str, Any] = {
        "status": "ok",
        "day": "2026-12-14",
        "owned": 120,
        "owed": 20,
        "net_worth": 100,
        "holdings_without_a_price": 0,
        "lines": [{"holding_id": str(uuid.uuid4()), "value": 120, "price_per_unit": None}],
    }
    note_holdings(seen, result)
    assert seen.lines[-1] == {
        "day": "2026-12-14",
        "owned": 120,
        "owed": 20,
        "net_worth": 100,
        "holdings_without_a_price": 0,
    }


def _rupiah_savings_for_a_yen_home(rate: Decimal) -> Line:
    day = date(2026, 12, 14)
    savings = Holding(
        holding_id=uuid.uuid4(),
        side=HoldingSide.OWNED,
        kind=HoldingKind.SAVINGS,
        name="tabungan",
        unit="IDR",
        added_on=day,
        closed_on=None,
        yearly_rate_bps=None,
        amounts=[(day, 5_000_000)],
    )
    price = Price(rate, datetime(2026, 12, 14, tzinfo=UTC), "test")
    return Line(savings, 5_000_000, price, 47_000, False, False, day)


def test_a_price_below_one_keeps_its_digits_and_stays_out_of_the_figures() -> None:
    savings = _rupiah_savings_for_a_yen_home(Decimal("0.00940123"))
    line = line_for_model(savings, date(2026, 12, 14), words_for("en"))
    assert line["price_per_unit"] == "0.009401"
    seen = HoldingsSeen()
    result: dict[str, Any] = {
        "status": "ok",
        "day": "2026-12-14",
        "owned": 47_000,
        "owed": 1_000,
        "net_worth": 46_000,
        "holdings_without_a_price": 0,
        "lines": [line],
    }
    note_holdings(seen, result)
    assert seen.figures == {47_000, 1_000, 46_000}


async def test_a_day_past_2100_gets_a_status_instead_of_holdings(databases: Databases) -> None:
    """The model picks the day: one far off is answered, never left to fail the question."""
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        await add_holding(client, user_id, LAND, yearly_rate_bps=5000)
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with databases.app.connect() as connection:
        await scope_to(connection, owner)
        far = await holdings_for_model(connection, owner, date(9999, 12, 31))
    assert far == {"status": "day_out_of_range"}
