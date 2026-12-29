"""Holdings questions code answers itself (D155): no model, the lookup's own figures, each
holding cited, and what a total leaves out said. Anything code isn't sure of goes on to the
rows or the agent as before."""

import json
import uuid
from dataclasses import dataclass
from decimal import Decimal

import pytest
from sqlalchemy import select

from ava.metadata.tables import request_routes

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.gold_person import GOLD_VALUE, grades_of, person_with_gold
from ...support.holding_fixtures import add_gold, add_price, add_stocks, switch_assets
from ...support.scripted_model import services_with
from .test_ask_fixed_replies import counting_model

GOLD_SHOWN = "Rp15.000.004"  # GOLD_VALUE as an answer writes it
LOAN = 4_000_000


@dataclass(frozen=True)
class Answered:
    text: str
    is_grounded: bool
    request_id: str
    model_calls: list[str]


async def _ask(databases: Databases, user_id: uuid.UUID, question: str, **body: str) -> Answered:
    calls: list[str] = []
    async with ava_client(databases.app, services_with(counting_model(calls))) as client:
        asked = {"user_id": str(user_id), "question": question, **body}
        response = await client.post("/v1/questions", json=asked, headers=headers())
    assert response.status_code == 200, response.text
    done = json.loads(response.text.splitlines()[-1])
    return Answered(done["answer"], done["is_grounded"], done["request_id"], calls)


async def _route_of(databases: Databases, request_id: str) -> str:
    async with databases.owner.connect() as connection:
        query = select(request_routes.c.route).where(
            request_routes.c.request_id == uuid.UUID(request_id)
        )
        return str(await connection.scalar(query))


async def _person_with_gold_and_a_loan(databases: Databases) -> uuid.UUID:
    user_id = await person_with_gold(databases)
    async with databases.owner.begin() as connection:
        await add_stocks(connection, user_id, LOAN)  # an owned Saham, worth the loan
    async with ava_client(databases.app, services_with(counting_model([]))) as client:
        loan = {"side": "owed", "kind": "loan", "name": "Pinjaman KTA", "unit": "IDR"}
        response = await client.post(
            f"/v1/people/{user_id}/holdings",
            json={**loan, "amount_minor": LOAN},
            headers=headers(),
        )
    assert response.status_code in (200, 201), response.text
    return user_id


async def test_one_holding_s_worth_is_answered_by_code_with_no_model(
    databases: Databases,
) -> None:
    user_id = await person_with_gold(databases)

    answered = await _ask(databases, user_id, "How much is my gold worth?")

    assert answered.model_calls == []
    assert GOLD_SHOWN in answered.text and "[holding:" in answered.text
    assert answered.text.startswith("Your gold, as of ")
    assert answered.is_grounded is True
    assert await _route_of(databases, answered.request_id) == "plain_holdings"


async def test_a_code_holdings_answer_passes_the_numbers_grade(databases: Databases) -> None:
    user_id = await person_with_gold(databases)

    answered = await _ask(databases, user_id, "emasku sekarang nilainya brp")

    graded = await grades_of(databases, answered.request_id)
    assert graded["numbers_from_tools"] is True
    assert GOLD_SHOWN in answered.text


async def test_net_worth_says_what_is_owned_and_owed(databases: Databases) -> None:
    user_id = await _person_with_gold_and_a_loan(databases)

    answered = await _ask(databases, user_id, "Berapa kekayaan bersihku sekarang?")

    assert answered.model_calls == []
    net = f"Rp{GOLD_VALUE:,}".replace(",", ".")  # gold and Saham, less the same as the loan
    assert answered.text.startswith("Kekayaan bersih per ")
    assert (
        f": {net}. Ini aset (" in answered.text and "dikurangi utang (Rp4.000.000)" in answered.text
    )
    assert "Pinjaman KTA" in answered.text and "(utang)" in answered.text
    assert answered.is_grounded is True


async def test_what_is_owed_lists_only_what_is_owed(databases: Databases) -> None:
    user_id = await _person_with_gold_and_a_loan(databases)

    answered = await _ask(databases, user_id, "How much do I owe?")

    assert answered.text.startswith("Everything you owe, as of ")
    assert "Rp4.000.000" in answered.text and "Pinjaman KTA" in answered.text
    assert "emas" not in answered.text
    assert answered.is_grounded is True


async def test_a_holding_with_no_price_is_shown_and_said_to_be_left_out(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await switch_assets(connection, user_id, is_on=True)
        await add_gold(connection, user_id, 10_000)  # and no gold price at all

    answered = await _ask(databases, user_id, "berapa total aset saya")

    assert answered.model_calls == []
    assert "belum ada harga" in answered.text
    assert "Belum dihitung karena belum ada harganya: 1." in answered.text
    assert "Tidak ada utang yang dicatat." in answered.text


async def test_the_biggest_holding_is_answered_by_code(databases: Databases) -> None:
    user_id = await _person_with_gold_and_a_loan(databases)

    answered = await _ask(databases, user_id, "Which of my holdings is worth the most?")

    assert answered.model_calls == []
    assert answered.text.startswith("The holding worth the most, as of ")
    assert GOLD_SHOWN in answered.text and "BBCA" not in answered.text


async def test_a_holding_the_words_can_t_place_goes_to_the_model(databases: Databases) -> None:
    """ "stocks" is no word of the person's "Saham": the model can tell, code can't."""
    user_id = await person_with_gold(databases)
    async with databases.owner.begin() as connection:
        await add_stocks(connection, user_id, 5_000_000)

    answered = await _ask(databases, user_id, "How much are my stocks worth?")

    assert answered.model_calls != []


async def test_a_word_code_doesn_t_know_goes_to_the_model(databases: Databases) -> None:
    user_id = await person_with_gold(databases)

    answered = await _ask(databases, user_id, "How much is my gold worth in dollars?")

    assert answered.model_calls != []


async def test_a_holdings_question_with_assets_off_goes_to_the_model(databases: Databases) -> None:
    user_id = await person_with_gold(databases, is_on=False)

    answered = await _ask(databases, user_id, "How much is my gold worth?")

    assert answered.model_calls != []


async def test_a_holdings_follow_up_goes_to_the_model(databases: Databases) -> None:
    user_id = await person_with_gold(databases)

    await _ask(databases, user_id, "kopi bulan ini?", channel="web")
    answered = await _ask(databases, user_id, "How much is my gold worth?", channel="web")

    assert answered.model_calls != []


async def test_a_japanese_holdings_question_goes_to_the_model(databases: Databases) -> None:
    user_id = await person_with_gold(databases)
    async with databases.owner.begin() as connection:
        await add_price(connection, "XAU", "IDR", Decimal("1500000.4"))

    answered = await _ask(databases, user_id, "私の純資産っていくら？")

    assert answered.model_calls != []


@pytest.mark.parametrize(
    "question",
    ["berapa nilai emas usaha saya?", "What's the business's gold worth?"],
)
async def test_a_business_s_gold_asked_in_a_personal_chat_goes_to_the_model(
    databases: Databases, question: str
) -> None:
    """Bug 206: holdings are a person's own (D51), so neither code nor the rows answer with
    the person's own gold; the agent says whose holdings they are."""
    user_id = await person_with_gold(databases)

    answered = await _ask(databases, user_id, question)

    assert answered.model_calls != []
    assert await _route_of(databases, answered.request_id) == "agent"
