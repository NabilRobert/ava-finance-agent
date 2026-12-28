"""What a username may be (src/ava/people/usernames.py, D144), and the database keeping two
people apart whatever the case (migration 0082)."""

import uuid

import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from ava.content.tables import users
from ava.people.usernames import typed_username, username_problem

from ...conftest import Databases
from ...support.ava_client import add_person


@pytest.mark.parametrize("typed", ["citra", "citra.w", "c_2026", "abc", "a" * 20])
def test_a_username_of_letters_digits_dots_and_underscores_is_fine(typed: str) -> None:
    assert username_problem(typed) is None


@pytest.mark.parametrize(
    ("typed", "problem"),
    [
        ("ab", "too_short"),
        ("a" * 21, "too_long"),
        ("2citra", "not_a_letter_first"),
        ("_citra", "not_a_letter_first"),
        ("citra wulan", "bad_characters"),
        ("citra\nwulan", "bad_characters"),
        ("t.me/citra", "bad_characters"),
        ("cítra", "bad_characters"),
        ("yosan", "refused"),
        ("admin", "refused"),
    ],
)
def test_a_username_breaking_a_rule_says_which(typed: str, problem: str) -> None:
    assert username_problem(typed_username(typed)) == problem


@pytest.mark.parametrize(
    "typed", ["yosan.admin", "yosan1", "my_yosan", "admin_01", "admin.citra", "sup.port", "help2"]
)
def test_a_name_passing_for_yosan_or_its_admin_is_refused_however_dressed(typed: str) -> None:
    assert username_problem(typed) == "refused"


@pytest.mark.parametrize("typed", ["badminton", "ava.citra", "citra_admin", "helpful"])
def test_a_name_only_containing_a_refused_word_elsewhere_is_fine(typed: str) -> None:
    assert username_problem(typed) is None


@pytest.mark.parametrize(
    "typed",
    ["y0san.admin", "y0san", "yo5an_resmi", "adm1n", "supp0rt", "yos4n", "r00t", "h3lp", "he1p"],
)
def test_a_digit_passing_for_a_letter_is_read_as_that_letter_and_refused(typed: str) -> None:
    assert username_problem(typed) == "refused"


@pytest.mark.parametrize("typed", ["citra2", "budi1990", "adi5", "yossan", "b4dminton"])
def test_ordinary_names_with_digits_and_misspellings_stay_fine(typed: str) -> None:
    assert username_problem(typed) is None


def test_what_is_typed_is_trimmed_without_its_at_and_in_lower_case() -> None:
    assert typed_username("  @Citra.W ") == "citra.w"


async def _named(databases: Databases, user_id: uuid.UUID, username: str) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(yosan_username=username)
        )


async def test_two_people_cannot_share_a_username(databases: Databases) -> None:
    first, second = await add_person(databases.app), await add_person(databases.app)
    name = f"c{uuid.uuid4().hex[:12]}"
    await _named(databases, first, name)
    with pytest.raises(IntegrityError):
        await _named(databases, second, name)


async def test_the_database_refuses_a_username_breaking_the_format(databases: Databases) -> None:
    with pytest.raises(IntegrityError):
        await _named(databases, await add_person(databases.app), "Citra Wulan")
