"""An off-topic question through Ask (D156 part 3): the refusal line from code with no model
call, unless a subject in it names one of the person's own entries ("bola" beside an entry
"Bola futsal"), which the model answers as today. Every message and entry is made up."""

import uuid
from datetime import date

from ava.ask.prompts import REFUSAL_LINES
from ava.content.tables import ledger_entries

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.scripted_model import services_with

# The fixed replies' own way of asking, shared rather than copied.
from .test_ask_fixed_replies import _answer, counting_model  # pyright: ignore[reportPrivateUsage]

QUESTION = "jadwal bola futsal kapan"


async def _add_entry(databases: Databases, user_id: uuid.UUID, name: str) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name=name,
                amount_minor=50000,
                currency="IDR",
                occurred_on=date(2026, 12, 20),
            )
        )


async def test_an_off_topic_question_is_refused_with_no_model(databases: Databases) -> None:
    calls: list[str] = []

    answer = await _answer(databases, services_with(counting_model(calls)), QUESTION)

    assert answer == REFUSAL_LINES["id"]
    assert calls == []


async def test_a_subject_naming_ones_own_entry_goes_to_the_model(databases: Databases) -> None:
    me = await add_person(databases.app)
    await _add_entry(databases, me, "Bola futsal")
    calls: list[str] = []

    answer = await _answer(databases, services_with(counting_model(calls)), QUESTION, me)

    assert answer == "The model's own words."
    assert calls == ["called"]


async def test_another_persons_entry_names_nothing_of_ones_own(databases: Databases) -> None:
    someone_else = await add_person(databases.app)
    await _add_entry(databases, someone_else, "Bola futsal")
    calls: list[str] = []

    answer = await _answer(databases, services_with(counting_model(calls)), QUESTION)

    assert answer == REFUSAL_LINES["id"]
