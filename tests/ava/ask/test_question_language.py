"""The language Ask answers in: the question's when it can be told, else the person's own.

A question under ten letters ("aset saya?", "資産は？") can't be judged, and naming English
for it made Yosan answer an Indonesian or Japanese person in English (src/ava/ask/answer.py).
"""

import pytest
from sqlalchemy import update

from ava.content.tables import users
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.request.owners import question_language

from ...conftest import Databases
from ...support.ava_client import add_person


async def _language_for(databases: Databases, saved: str | None, question: str) -> str:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(language=saved)
        )
        return await question_language(connection, user_id, question)


@pytest.mark.parametrize("question", ["aset saya?", "total aset", "saham?"])
async def test_a_short_question_is_answered_in_the_person_s_own_language(
    databases: Databases, question: str
) -> None:
    assert await _language_for(databases, "id", question) == "id"


@pytest.mark.usefixtures("japanese_on")
async def test_a_short_question_in_japanese_script_is_answered_in_japanese(
    databases: Databases,
) -> None:
    assert await _language_for(databases, "id", "資産は？") == "ja"


@pytest.mark.parametrize("question", ["我的资产？", "股票多少"])
async def test_a_short_question_in_chinese_characters_alone_takes_the_person_s_language(
    databases: Databases, question: str
) -> None:
    assert await _language_for(databases, "id", question) == "id"


async def test_a_short_question_from_a_person_with_no_language_is_answered_in_english(
    databases: Databases,
) -> None:
    assert await _language_for(databases, None, "saham?") == "en"


async def test_a_long_question_keeps_its_own_language_over_the_person_s(
    databases: Databases,
) -> None:
    question = "How much did I spend on coffee last month?"
    assert await _language_for(databases, "id", question) == "en"


@pytest.mark.parametrize(
    ("saved", "question", "language"),
    [
        ("en", "brp kpoi bulan ini", "id"),
        ("en", "dolar ku brp", "id"),
        ("id", "top 3 epxenses this month", "en"),
        ("id", "how mcuh did i spedn", "en"),
    ],
)
async def test_a_question_with_slips_in_its_words_keeps_its_own_language(
    databases: Databases, saved: str, question: str, language: str
) -> None:
    assert await _language_for(databases, saved, question) == language
