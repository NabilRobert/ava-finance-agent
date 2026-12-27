"""What a 👍 or 👎 gets when Ava's answer was warned about or is gone (bug 150;
whatsapp/ratings.py: rate_last_answer).

An answer shown with the ⚠️ warning is rated like any other: Ava counts it as failed, yet the
person read it. One Ava no longer has for them gets a line saying it can't be rated, not the
reply for a message it couldn't read.
"""

import uuid
from collections.abc import AsyncIterator

from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import delete, select

from ava.ask.prompts import SMALL_TALK_LINES
from ava.metadata.tables import feedback, requests
from bot.lines_id import ID as BOT_ID

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

QUESTION = "berapa pengeluaranku buat kopi bulan ini?"  # code doesn't read "kopi" (D125)
NOT_READ = SMALL_TALK_LINES["no_words"]["id"]  # what a lone 👍 gets with nothing to rate


def _answering(answer: str) -> FunctionModel:
    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        yield answer

    return FunctionModel(stream_function=stream)


async def _ratings(databases: Databases) -> list[str]:
    async with databases.owner.connect() as connection:
        rows = await connection.execute(select(feedback.c.rating))
    return [str(rating) for (rating,) in rows.all()]


async def test_a_thumb_on_an_answer_shown_with_the_warning_is_kept(databases: Databases) -> None:
    """It cites an entry Yosan never read, so Ava counts it as failed."""
    _, lid = await connected_person(databases.app)
    invented = _answering(f"Kopi Rp35.000 [entry:{uuid.uuid4()}]")
    async with talk(databases.app, invented) as chat:
        assert "⚠️" in (await chat.say(lid, QUESTION))[-1]
        assert await chat.say(lid, "👎") == [BOT_ID.answer_rated]
    assert await _ratings(databases) == ["down"]


async def test_a_thumb_on_an_answer_that_is_gone_says_it_cannot_be_rated(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, _answering("Pengeluaranmu bulan ini belum ada.")) as chat:
        await chat.say(lid, QUESTION)
        async with databases.owner.begin() as connection:
            await connection.execute(delete(requests))
        assert await chat.say(lid, "👍") == [BOT_ID.rating_gone]
        assert await chat.say(lid, "👍") == [NOT_READ]  # forgotten: nothing left to rate
    assert await _ratings(databases) == []
