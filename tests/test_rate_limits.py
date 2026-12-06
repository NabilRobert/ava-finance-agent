"""Per-person limits and the bot's reply cap (D38, rule 12)."""

import uuid
from dataclasses import replace
from typing import Any

import httpx
from aiogram.methods import EditMessageText, SendMessage
from sqlalchemy import select

from ava.metadata.tables import requests
from ava.rate_limits import PersonLimits
from bot.answers import _final_text, _Streamed  # pyright: ignore[reportPrivateUsage]
from bot.lines_en import EN
from bot.newcomer_limit import NewcomerLimit
from bot.reply_limit import REPLIES_PER_MINUTE, ReplyLimit
from tests.ava_client import add_person, ava_client, headers
from tests.conftest import Databases
from tests.scripted_model import scripted_model, services_with


def _strict(questions: int = 1, entries: int = 1) -> Any:
    services = services_with(scripted_model(None, lambda _results: "Halo."))
    return replace(services, limits=PersonLimits(questions=questions, entries=entries))


async def _ask(
    client: httpx.AsyncClient, user_id: uuid.UUID, key: str | None = None
) -> httpx.Response:
    body = {"user_id": str(user_id), "question": "Berapa kopi?"}
    return await client.post("/v1/questions", json=body, headers=headers(key))


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID) -> httpx.Response:
    body = {"user_id": str(user_id), "text": "kopi 35rb"}
    return await client.post("/v1/entries/drafts", json=body, headers=headers())


async def test_a_question_past_the_limit_is_refused_and_recorded(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, _strict(questions=1)) as client:
        first = await _ask(client, me)
        second = await _ask(client, me)
    assert first.status_code == 200
    assert (second.status_code, second.json()["reason"]) == (429, "rate_limited")
    async with databases.owner.connect() as connection:
        reasons = (await connection.scalars(select(requests.c.refusal_reason))).all()
    assert "rate_limited" in reasons


async def test_a_repeat_of_an_answered_request_never_counts(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, _strict(questions=1)) as client:
        await _ask(client, me, key="same-question")
        repeat = await _ask(client, me, key="same-question")
    assert repeat.status_code == 200


async def test_one_persons_limit_leaves_everyone_else_alone(databases: Databases) -> None:
    me, someone_else = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app, _strict(entries=1)) as client:
        await _draft(client, me)
        mine = await _draft(client, me)
        theirs = await _draft(client, someone_else)
    assert (mine.status_code, mine.json()["reason"]) == (429, "rate_limited")
    assert theirs.json()["status"] == "draft"


def test_the_bot_says_to_slow_down_when_ava_refuses_for_the_limit() -> None:
    streamed = _Streamed.__new__(_Streamed)
    streamed.pieces = []
    refusal: dict[str, object] = {"type": "refused", "status": "refused", "reason": "rate_limited"}
    assert _final_text(streamed, refusal, EN).as_kwargs()["text"] == EN.slow_down


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.waits: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


async def _send(limit: ReplyLimit, method: Any) -> None:
    async def make_request(_bot: Any, _method: Any) -> None:
        return None

    await limit(make_request, None, method)  # type: ignore[arg-type]


async def test_the_bot_waits_once_it_has_sent_its_minutes_worth() -> None:
    clock = FakeClock()
    limit = ReplyLimit(per_minute=2, clock=clock, sleep=clock.sleep)
    message = SendMessage(chat_id=1, text="hi")
    for _ in range(3):
        await _send(limit, message)
    assert clock.waits == [60.0]


async def test_edits_that_stream_an_answer_do_not_count() -> None:
    clock = FakeClock()
    limit = ReplyLimit(per_minute=1, clock=clock, sleep=clock.sleep)
    for _ in range(5):
        await _send(limit, EditMessageText(chat_id=1, message_id=1, text="..."))
    await _send(limit, SendMessage(chat_id=1, text="hi"))
    assert clock.waits == []


def test_newcomers_together_get_at_most_half_the_bots_replies() -> None:
    newcomers = NewcomerLimit()
    answered = [newcomers.may_reply(telegram_id) for telegram_id in range(30)]
    assert answered.count(True) == REPLIES_PER_MINUTE // 2
