"""The second look (D155) through /v1/questions: a slip is read and said, small talk is
left out, and a second look that finds nothing, or a slip near a word that changes the
meaning, goes to the AI. The person has two coffees today, one last month, and petrol last
month only (recipe_people.py)."""

import uuid

from sqlalchemy import select

from ava.metadata.tables import steps

from ...conftest import Databases
from ...support.recipe_people import Answered, ask, person, route_of


async def test_a_slipped_name_is_read_and_the_answer_says_how(databases: Databases) -> None:
    user_id, _ = await person(databases)

    answered = await ask(databases, user_id, "berapa kpoi bulan ini")

    assert answered.model_calls == []
    assert 'pengeluaran untuk "kopi": Rp55.000, dari 2 catatan.' in answered.text
    assert answered.text.endswith("Dibaca: kopi (kamu tulis: kpoi).")
    assert answered.final["is_grounded"] is True


async def test_an_answer_after_the_second_look_keeps_its_own_route(databases: Databases) -> None:
    user_id, _ = await person(databases)

    first = await ask(databases, user_id, "berapa kopi bulan ini")
    second = await ask(databases, user_id, "berapa kpoi bulan ini")

    assert await route_of(databases, first) == "recipe_question"
    assert await route_of(databases, second) == "recipe_second_look"


async def test_small_talk_around_a_question_is_left_out(databases: Databases) -> None:
    user_id, _ = await person(databases)

    answered = await ask(databases, user_id, "eh min mau nanya dong, brp kopi bulan ini")

    assert answered.model_calls == []
    assert 'pengeluaran untuk "kopi": Rp55.000' in answered.text
    assert "Dibaca" not in answered.text


async def test_a_second_look_that_finds_nothing_goes_to_the_ai(databases: Databases) -> None:
    user_id, _ = await person(databases)

    answered = await ask(databases, user_id, "brp bensni bulan ini")

    assert answered.model_calls != []


async def test_a_slip_near_a_word_that_changes_the_meaning_goes_to_the_ai(
    databases: Databases,
) -> None:
    user_id, _ = await person(databases)

    answered = await ask(databases, user_id, "brp kopi tnapa susu bulan ini")

    assert answered.model_calls != []


async def _steps_of(databases: Databases, answered: Answered) -> list[tuple[str, int]]:
    async with databases.owner.connect() as connection:
        request = uuid.UUID(str(answered.final["request_id"]))
        query = select(steps.c.step_kind, steps.c.attempt).where(steps.c.request_id == request)
        return [(str(kind), int(attempt)) for kind, attempt in await connection.execute(query)]


async def test_a_question_code_cannot_read_records_no_search_of_its_own(
    databases: Databases,
) -> None:
    user_id, _ = await person(databases)

    answered = await ask(databases, user_id, "berapa kopi sebelum april")

    assert answered.model_calls != []
    assert [
        step for step in await _steps_of(databases, answered) if step[0] == "find_entries"
    ] == []


async def test_a_second_look_s_search_is_its_second_attempt(databases: Databases) -> None:
    user_id, _ = await person(databases)

    answered = await ask(databases, user_id, "berapa kpoi bulan ini")

    found = [step for step in await _steps_of(databases, answered) if step[0] == "find_entries"]
    assert found == [("find_entries", 1), ("find_entries", 2)]
