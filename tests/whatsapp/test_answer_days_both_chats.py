"""The days in an answer's list of entries, as both chats show them: as Ava wrote them. The
bot never makes a real date of one, so a day that doesn't exist can't stop the answer (bug
305), and the server's clock can't take a year away (bug 304)."""

from collections.abc import AsyncIterator
from datetime import UTC, date, datetime

import pytest
from aiogram import Bot
from aiogram.types import Chat, Message, User
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, FunctionModel

from ava_client import AvaClient
from bot.answers import stream_answer
from bot.formatting import answer_text
from bot.language import Language
from bot.replies import LINES

from ..conftest import Databases
from ..support.ava_client import CALLER_KEY, ava_client
from ..support.fake_telegram import FAKE_TOKEN, FakeSession, texts_to
from ..support.scripted_model import services_with
from ..support.whatsapp_people import TELEGRAM_ID, connected_person, ready_person
from ..support.whatsapp_talk import talk

QUESTION = "berapa pengeluaranku buat kopi bulan ini?"  # code doesn't read "kopi" (D125)
LAST_SENTENCE = "Itu saja."
NO_SUCH_DAY = "31 Apr"  # in no year; "29 Feb" is the same in a year without it


def _listing(day: str) -> FunctionModel:
    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        yield f"Ini daftarnya:\n\n- Fore | {day} | Rp38.000\n\n{LAST_SENTENCE}"

    return FunctionModel(stream_function=stream)


def _is_whole(shown: str) -> bool:
    return all(piece in shown for piece in ("Fore", NO_SUCH_DAY, "Rp38.000", LAST_SENTENCE))


async def test_whatsapp_sends_the_whole_answer_when_a_day_in_it_doesnt_exist(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, _listing(NO_SUCH_DAY)) as chat:
        answer = (await chat.say(lid, QUESTION))[-1]
    assert _is_whole(answer)


async def test_telegram_shows_the_whole_answer_when_a_day_in_it_doesnt_exist(
    databases: Databases,
) -> None:
    user_id = await ready_person(databases.app)
    session = FakeSession()
    question = Message(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=TELEGRAM_ID, type="private"),
        from_user=User(id=TELEGRAM_ID, is_bot=False, first_name="Rina"),
        text=QUESTION,
    ).as_(Bot(FAKE_TOKEN, session=session))
    async with ava_client(databases.app, services_with(_listing(NO_SUCH_DAY))) as http:
        await stream_answer(
            question, AvaClient(http, CALLER_KEY, "telegram"), str(user_id), QUESTION
        )
    assert _is_whole(texts_to(session, TELEGRAM_ID)[-1])


@pytest.mark.parametrize(
    ("language", "with_year", "without_year"),
    [("en", "1 Jan {year}", "2 Jan"), ("id", "1 Jan {year}", "2 Jan"), ("ja", "{year}/1/1", "1/2")],
)
def test_a_day_keeps_its_year_only_if_one_was_written(
    language: Language, with_year: str, without_year: str
) -> None:
    """Even the year the server is in: for its first hours, 1 January in Indonesia is still
    last year on the server."""
    servers_year = date.today().year
    written = f"- Fore | 1 Jan {servers_year} | Rp38.000\n- Kopi | 2 Jan | Rp32.000"
    rows = answer_text(written, LINES[language]).render()[0].split("\n")[1:]
    assert [" ".join(row.split()) for row in rows] == [
        f"Fore {with_year.format(year=servers_year)} Rp38.000",
        f"Kopi {without_year} Rp32.000",
    ]
