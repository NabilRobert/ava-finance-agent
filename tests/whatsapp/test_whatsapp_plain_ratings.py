"""👍 rates an answer code wrote with no model (D125) as it rates the model's (A7, D117),
and the day's first one says so (D128): D125 keeps the thumbs on these answers, and most
rated answers will be code-written."""

from sqlalchemy import select

from ava.metadata.tables import feedback, request_routes
from bot.lines_id import ID as BOT_ID
from whatsapp.rating_line import RATING_LINES

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk
from .test_whatsapp_ratings import CountedModel

PLAIN_QUESTION = "berapa pengeluaranku bulan ini?"  # every word known: code answers it
NOTHING_NOTED = "Belum ada pengeluaran yang dicatat untuk"  # a new person has no entries


async def test_a_thumb_after_a_code_written_answer_is_kept_for_that_request_with_thanks(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    counted = CountedModel()
    async with talk(databases.app, counted.model()) as chat:
        answered = await chat.say(lid, PLAIN_QUESTION)
        assert answered[-1].startswith(NOTHING_NOTED)
        assert answered[-1].endswith(RATING_LINES["id"])  # the day's first answer (D128)
        assert await chat.say(lid, "👍") == [BOT_ID.answer_rated]
    assert counted.calls == 0  # code wrote the answer
    assert await _rated_routes(databases) == [("up", "plain_question")]


async def _rated_routes(databases: Databases) -> list[tuple[str, str]]:
    """Each rating with the route of the request it rates."""
    query = select(feedback.c.rating, request_routes.c.route).join(
        request_routes, request_routes.c.request_id == feedback.c.request_id
    )
    async with databases.owner.connect() as connection:
        rows = await connection.execute(query)
    return [(str(rating), str(route)) for rating, route in rows.all()]


async def test_a_quick_question_word_gets_the_rating_line_and_its_thumb_is_kept(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        answered = await chat.say(lid, "sisa")  # the quick question "what is left" (D125)
        assert answered[-1].endswith(RATING_LINES["id"])
        assert await chat.say(lid, "👎") == [BOT_ID.answer_rated]
    assert await _rated_routes(databases) == [("down", "plain_question")]
