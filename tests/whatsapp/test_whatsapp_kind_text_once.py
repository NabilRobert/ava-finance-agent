"""The model's own kind text on WhatsApp (bug 251): sent once, as plain lines, with no "was
this helpful?" line and nothing a 👎 rates; an answer that breaks off gets no line either.
Made-up people and words."""

from collections.abc import AsyncIterator

from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import func, select

from ava.ask.kind_line import kind_text
from ava.metadata.tables import feedback
from whatsapp.rating_line import RATING_LINES

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk
from .test_whatsapp_ratings import CountedModel

QUESTION = "semuanya terasa berat, apa yang harus aku lakukan?"  # code reads no line here
PLAIN = kind_text("plain", "id")


def _breaks_off() -> FunctionModel:
    """Starts an answer, then fails before it ends."""

    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        yield "Pengeluaranmu "
        raise ConnectionError("the provider closed the stream")

    return FunctionModel(stream_function=stream)


async def test_the_models_kind_text_goes_once_with_no_rating_line(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    counted = CountedModel(f"{PLAIN}\n\n{PLAIN}")
    async with talk(databases.app, counted.model()) as chat:
        said = await chat.say(lid, QUESTION)
        await chat.say(lid, "👎")
    assert counted.calls == 1  # the model wrote it, not code
    assert said == [PLAIN]
    assert RATING_LINES["id"] not in "\n".join(said)
    async with databases.owner.connect() as connection:
        assert await connection.scalar(select(func.count()).select_from(feedback)) == 0


async def test_an_ordinary_first_answer_still_gets_the_rating_line(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel("Belum ada catatan bulan ini.").model()) as chat:
        said = await chat.say(lid, QUESTION)
    assert RATING_LINES["id"] in "\n".join(said)


async def test_an_answer_that_breaks_off_gets_no_rating_line(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, _breaks_off()) as chat:
        said = await chat.say(lid, QUESTION)
    assert RATING_LINES["id"] not in "\n".join(said)
