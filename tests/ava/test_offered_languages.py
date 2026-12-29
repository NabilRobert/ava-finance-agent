"""Japanese switched off, not deleted (D154): only the offered languages may be chosen or
answered in, a saved Japanese reads English and stays saved, a Japanese question is still
answered, and putting "ja" back in the list brings it all back.

Every person here is made up for the test.
"""

import uuid

import pytest
from sqlalchemy import select, update

from ava.agreement.chat_notice import language_of
from ava.content.tables import users
from ava.offered_languages import OFFERED_LANGUAGES, offered_or_fallback
from ava.people.setup import reach_of, setup_state
from ava.request.owners import question_language, saved_language

from ..conftest import Databases
from ..support.ava_client import add_person, ava_client, headers

JAPANESE_QUESTION = "今月の支出はいくらですか？"


async def _saved_as(databases: Databases, language: str) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(language=language, language_chosen=True)
        )
    return user_id


def test_indonesian_and_english_are_offered_and_japanese_is_not() -> None:
    assert OFFERED_LANGUAGES == ("id", "en")
    assert [offered_or_fallback(code) for code in ("id", "en", "ja", None)] == [
        "id",
        "en",
        "en",
        "en",
    ]


async def test_a_saved_japanese_reads_english_and_stays_saved(databases: Databases) -> None:
    user_id = await _saved_as(databases, "ja")
    async with databases.owner.connect() as connection:
        state = await setup_state(connection, user_id)
        reach = await reach_of(connection, user_id)
        saved = await saved_language(connection, user_id)
        stored = await connection.scalar(select(users.c.language).where(users.c.user_id == user_id))
    assert (state["chosen_language"], reach["language"], saved) == ("en", "en", "en")
    assert language_of("ja") == "en"
    assert stored == "ja"


async def test_a_japanese_question_is_answered_in_the_persons_language(
    databases: Databases,
) -> None:
    user_id = await _saved_as(databases, "id")
    async with databases.owner.connect() as connection:
        language = await question_language(connection, user_id, JAPANESE_QUESTION)
    assert language == "id"


async def test_japanese_cant_be_chosen_in_the_setup(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        refused = await client.put(
            f"/v1/people/{user_id}/setup", json={"language": "ja"}, headers=headers()
        )
        chosen = await client.put(
            f"/v1/people/{user_id}/setup", json={"language": "en"}, headers=headers()
        )
    assert (refused.status_code, chosen.status_code) == (422, 200)
    assert "isn't offered now" in refused.text


@pytest.mark.usefixtures("japanese_on")
async def test_putting_japanese_back_in_the_list_brings_it_back(databases: Databases) -> None:
    user_id = await _saved_as(databases, "ja")
    async with databases.owner.connect() as connection:
        state = await setup_state(connection, user_id)
        asked = await question_language(connection, user_id, JAPANESE_QUESTION)
    async with ava_client(databases.app) as client:
        chosen = await client.put(
            f"/v1/people/{user_id}/setup", json={"language": "ja"}, headers=headers()
        )
    assert (state["chosen_language"], asked, chosen.status_code) == ("ja", "ja", 200)
