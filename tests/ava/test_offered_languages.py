"""Japanese switched off, not deleted (D154): only the offered languages may be chosen or
answered in, a saved Japanese reads English and stays saved, a Japanese question is still
answered, and AVA_JAPANESE_ON, off when unset, brings it all back.

Every person here is made up for the test.
"""

import uuid

import pytest
from sqlalchemy import select, update

from ava.agreement.chat_notice import language_of
from ava.content.tables import users
from ava.offered_languages import (
    BASE_LANGUAGES,
    offered_languages,
    offered_or_fallback,
    switch_japanese,
)
from ava.people.setup import reach_of, setup_state
from ava.request.owners import question_language, saved_language
from ava.settings import AvaSettings
from ava_client import AvaClient
from bot.language import ask_ava_for_languages, take_offered

from ..conftest import Databases
from ..support.ava_client import CALLER_KEY, add_person, ava_client, headers
from ..support.offered_choices import JAPANESE_NAME, labels_on_each_channel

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
    assert offered_languages() == ("id", "en")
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


async def _offered_by_an_ava_with(databases: Databases, user_id: uuid.UUID) -> tuple[str, int]:
    """Starts an Ava as the server's .env sets it and lets the chats and the web ask it for its
    languages, as they do when they start. Then the language the person reads, by what they
    saved before, and Ava's answer when they choose Japanese."""
    async with ava_client(databases.app) as http:
        await ask_ava_for_languages(AvaClient(http, CALLER_KEY, "telegram"))
        async with databases.owner.connect() as connection:
            state = await setup_state(connection, user_id)
        chosen = await http.put(
            f"/v1/people/{user_id}/setup", json={"language": "ja"}, headers=headers()
        )
    return str(state["chosen_language"]), chosen.status_code


async def test_japanese_is_off_until_the_setting_turns_it_on_everywhere(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert AvaSettings(_env_file=None).japanese_on is False  # pyright: ignore[reportCallIssue] -- pydantic-settings' own init argument
    user_id = await _saved_as(databases, "ja")
    try:
        assert await _offered_by_an_ava_with(databases, user_id) == ("en", 422)
        assert JAPANESE_NAME not in " ".join(labels_on_each_channel())
        monkeypatch.setenv("AVA_JAPANESE_ON", "true")
        assert await _offered_by_an_ava_with(databases, user_id) == ("ja", 200)
        labels = labels_on_each_channel()
        assert (sum(JAPANESE_NAME in label for label in labels), "ja" in labels) == (3, True)
    finally:
        switch_japanese(False)
        take_offered(BASE_LANGUAGES)
