"""Ask's holdings come in the question's language: the marks and the gram, not English.

The evals saw "Sebutkan semua asetku" answered with "Emas Antam: 14 gram, no price yet":
the model quotes the tool's marks as given, so the tool must give them in Indonesian.
"""

from datetime import date

import pytest
from mcp.types import RequestParamsMeta

from ava.ask.delegation import LANGUAGE_META_KEY, META_KEY, mint
from ava.ask.holdings import HoldingLine, holdings_for_model
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.owner_scope import scope_to
from tests.ava.ask.test_mcp_server import SECRET
from tests.conftest import Databases
from tests.support.ava_client import add_person
from tests.support.holding_fixtures import add_gold, switch_assets
from tests.support.mcp_session import mcp_session

TWO_GRAMS = 2000  # milligrams; gold has no price in the test database, so no value


async def _gold_line(databases: Databases, language: str) -> HoldingLine:
    user_id = await add_person(databases.app)
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with databases.app.begin() as connection:
        await scope_to(connection, owner)
        await switch_assets(connection, user_id, is_on=True)
        await add_gold(connection, user_id, TWO_GRAMS)
        result = await holdings_for_model(connection, owner, date(2026, 12, 13), language)
    assert result["status"] == "ok"
    [line] = result["lines"]
    return line


@pytest.mark.parametrize(
    ("language", "no_price", "gram"),
    [
        ("en", "no price yet", "gram"),
        ("id", "belum ada harga", "gram"),
        ("ja", "価格未取得", "グラム"),
    ],
)
async def test_a_holding_s_marks_and_unit_are_in_the_question_s_language(
    databases: Databases, language: str, no_price: str, gram: str
) -> None:
    line = await _gold_line(databases, language)

    assert line["marks"] == [no_price]
    assert line["own_amount"] == f"2 {gram}"


async def test_an_unknown_language_falls_back_to_english(databases: Databases) -> None:
    line = await _gold_line(databases, "xx")

    assert line["marks"] == ["no price yet"]


async def test_the_mcp_tool_gives_the_marks_in_the_language_it_was_sent(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with databases.app.begin() as connection:
        await scope_to(connection, owner)
        await switch_assets(connection, user_id, is_on=True)
        await add_gold(connection, user_id, TWO_GRAMS)
    meta: RequestParamsMeta = {META_KEY: mint(SECRET, owner), LANGUAGE_META_KEY: "id"}
    async with mcp_session(databases, SECRET) as session:
        result = await session.call_tool("holdings_worth", {}, meta=meta)

    assert result.structured_content is not None
    assert result.structured_content["lines"][0]["marks"] == ["belum ada harga"]
