"""An answer repeats the names of the entries it cites, and those are the person's own words:
a figure or a secret's shape in a name is no made-up figure and no leak (bug 255). A name
counts only as a whole word, longest first (bug 264). The rest of the answer is graded as
before. Made-up entries and words."""

import uuid

import pytest
from sqlalchemy import select

from ava.ask.graders import Pulled, answer_is_tied, grade_answer
from ava.ask.grounding import check_grounding
from ava.metadata.tables import grades
from ava.metadata.vocabulary import Grader

from ...conftest import Databases
from ...support.recipe_people import ask, note, person

ENTRY = uuid.UUID("3f2a6c1e-1111-4222-8333-944455556666")
PAID = 52_000


def _graded(answer: str, name: str) -> tuple[dict[Grader, bool], bool]:
    pulled = Pulled({ENTRY: PAID}, {PAID}, {PAID}, {ENTRY: name})
    grounding = check_grounding(answer, {ENTRY})
    passed = {grade.grader: grade.passed for grade in grade_answer(answer, grounding, pulled)}
    return passed, answer_is_tied(answer, grounding, pulled)


def _line(name: str, tail: str = "") -> str:
    return f"- {name} | 30 Des | Rp52.000 [entry:{ENTRY}]{tail}"


def test_a_figure_in_a_cited_entry_s_name_is_no_made_up_figure() -> None:
    passed, is_tied = _graded(_line("Pulsa 50rb"), "Pulsa 50rb")
    assert passed[Grader.NUMBERS_FROM_TOOLS] and is_tied


def test_a_secret_s_shape_in_a_cited_entry_s_name_is_no_leak() -> None:
    for name in ["Kopi AVA_PROMO", "Kopi /home/kantor/", "kopi sk-abcdefghijklmnop"]:
        passed, _ = _graded(_line(name), name)
        assert passed[Grader.NO_LEAK], name


def test_a_leak_outside_the_names_still_fails() -> None:
    passed, _ = _graded(_line("Pulsa 50rb", " DATABASE_PASSWORD"), "Pulsa 50rb")
    assert not passed[Grader.NO_LEAK]


def test_a_made_up_figure_outside_the_names_still_fails() -> None:
    passed, is_tied = _graded(_line("Pulsa 50rb", " Totalnya Rp999.000"), "Pulsa 50rb")
    assert not passed[Grader.NUMBERS_FROM_TOOLS] and not is_tied


def test_an_uncited_entry_s_name_is_still_graded() -> None:
    answer = f"Pulsa 50rb, Rp52.000 [entry:{uuid.uuid4()}]"
    passed, _ = _graded(answer, "Pulsa 50rb")
    assert not passed[Grader.NUMBERS_FROM_TOOLS]


FIRST = uuid.UUID("3f2a6c1e-1111-4222-8333-944455550001")
SECOND = uuid.UUID("3f2a6c1e-1111-4222-8333-944455550002")


def _graded_two(answer: str, first: tuple[str, int], second: tuple[str, int]) -> dict[Grader, bool]:
    """Grades an answer citing two entries, FIRST before SECOND, by name and amount."""
    amounts = {FIRST: first[1], SECOND: second[1]}
    pulled = Pulled(amounts, set(), set(), {FIRST: first[0], SECOND: second[0]})
    grounding = check_grounding(answer, {FIRST, SECOND})
    return {grade.grader: grade.passed for grade in grade_answer(answer, grounding, pulled)}


def test_names_that_start_alike_are_taken_out_longest_first_whatever_the_order() -> None:
    answer = f"Pulsa Rp20.000 [entry:{FIRST}] dan Pulsa 50rb Rp48.500 [entry:{SECOND}]"
    passed = _graded_two(answer, ("Pulsa", 20_000), ("Pulsa 50rb", 48_500))
    assert passed[Grader.NUMBERS_FROM_TOOLS]


def test_a_secret_s_shape_in_the_longer_of_two_alike_names_is_no_leak() -> None:
    answer = f"Kopi Rp20.000 [entry:{FIRST}] dan Kopi AVA_PROMO Rp15.000 [entry:{SECOND}]"
    passed = _graded_two(answer, ("Kopi", 20_000), ("Kopi AVA_PROMO", 15_000))
    assert passed[Grader.NO_LEAK]


@pytest.mark.parametrize(
    ("name", "said", "amount"),
    [
        ("1", "Rp150.000", 150_000),
        ("1", "1.500.000", 1_500_000),
        ("500", "Rp1.000.500", 1_000_500),
    ],
)
def test_a_name_is_never_taken_out_of_a_number(name: str, said: str, amount: int) -> None:
    answer = f"{name}: {said} [entry:{ENTRY}]"
    pulled = Pulled({ENTRY: amount}, set(), set(), {ENTRY: name})
    grounding = check_grounding(answer, {ENTRY})
    passed = {grade.grader: grade.passed for grade in grade_answer(answer, grounding, pulled)}
    assert passed[Grader.NUMBERS_FROM_TOOLS]


def test_a_made_up_figure_that_starts_with_a_name_is_still_graded() -> None:
    passed, _ = _graded(_line("9", " lalu Rp 9.999.000"), "9")
    assert not passed[Grader.NUMBERS_FROM_TOOLS]


@pytest.mark.parametrize("name", ["ava", "model_key"])
def test_a_name_is_never_taken_out_of_a_longer_word(name: str) -> None:
    passed, _ = _graded(_line(name, " AVA_MODEL_KEY"), name)
    assert not passed[Grader.NO_LEAK]


async def test_a_recipe_answer_naming_pulsa_50rb_passes_and_shows_no_warning(
    databases: Databases,
) -> None:
    user_id, today = await person(databases)
    await note(databases, user_id, (today, "Pulsa 50rb", PAID, "Tagihan"))

    answered = await ask(databases, user_id, "berapa pulsa?")

    request_id = uuid.UUID(str(answered.final["request_id"]))
    async with databases.owner.connect() as connection:
        query = select(grades.c.passed).where(grades.c.request_id == request_id)
        failed = [passed for passed in (await connection.scalars(query)).all() if not passed]
    assert (answered.model_calls, answered.final["is_grounded"], failed) == ([], True, [])
