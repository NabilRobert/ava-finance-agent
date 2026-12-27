"""The "typing…" sign while Ask writes an answer (D116): shown from the question to the answer,
stopped before the answer is sent, and never in the answer's way. A broken, refused or silent
WAHA loses the sign, never the answer. All data made up; the fake WAHA keeps every call."""

import asyncio
import json
import time

import pytest

from bot.lines_id import ID as BOT_ID
from whatsapp.typing_sign import typing_in

from ..conftest import Databases
from ..support.scripted_model import slow_model
from ..support.whatsapp_fixtures import HANG_SECONDS, FakeWaha, gateway_for, new_lid
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

QUESTION = "berapa total kopi bulan ini?"
ANSWER_START = "Looking"  # slow_model's first word
CHAT = "628120000031@c.us"


def _calls_in(waha: FakeWaha, chat: str) -> list[str]:
    """The typing calls and replies one chat got, in order: "start", "stop", "text"."""
    names = {"/api/startTyping": "start", "/api/stopTyping": "stop", "/api/sendText": "text"}
    calls: list[str] = []
    for request in waha.requests:
        name = names.get(request.url.path)
        if name is not None and json.loads(request.content)["chatId"] == chat:
            calls.append(name)
    return calls


async def test_a_question_shows_typing_until_the_answer_then_stops_before_sending(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, slow_model(0.05)) as chat:
        [answer] = await chat.say(lid, QUESTION)
        assert ANSWER_START in answer
        assert _calls_in(chat.waha, lid) == ["start", "stop", "text"]


async def test_a_failed_answer_stops_typing_and_still_says_so(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:  # its model fails: Ava's stream ends in an error
        assert await chat.say(lid, QUESTION) == [BOT_ID.answer_failed]
        assert _calls_in(chat.waha, lid) == ["start", "stop", "text"]


@pytest.mark.parametrize("fault", ["error", "refused"])
async def test_a_typing_call_that_fails_loses_the_sign_never_the_answer(
    databases: Databases, fault: str
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, slow_model(0.05)) as chat:
        chat.waha.typing_fault = "error" if fault == "error" else "refused"
        [answer] = await chat.say(lid, QUESTION)
        assert ANSWER_START in answer
        # One try, no retry, and no stop sent to a WAHA that just failed.
        assert _calls_in(chat.waha, lid) == ["start", "text"]


async def test_a_typing_call_that_hangs_is_dropped_and_the_answer_comes_on_time(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("whatsapp.typing_sign.TYPING_CALL_SECONDS", 0.05)
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, slow_model(0.05)) as chat:
        chat.waha.typing_fault = "hang"
        began = time.monotonic()
        [answer] = await chat.say(lid, QUESTION)
        assert ANSWER_START in answer
        assert time.monotonic() - began < HANG_SECONDS / 4
        assert _calls_in(chat.waha, lid) == ["start", "text"]


async def test_typing_is_renewed_while_a_long_answer_is_written(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("whatsapp.typing_sign.TYPING_RENEW_SECONDS", 0.05)
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, slow_model(0.4)) as chat:
        [answer] = await chat.say(lid, QUESTION)
        calls = _calls_in(chat.waha, lid)
    assert ANSWER_START in answer
    assert calls.count("start") >= 3
    assert calls[-2:] == ["stop", "text"] and calls.count("stop") == 1


async def test_two_people_asking_at_once_each_get_their_own_sign(databases: Databases) -> None:
    _, first = await connected_person(databases.app, telegram_user_id=None)
    _, second = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, slow_model(0.1)) as chat:
        await asyncio.gather(chat.say(first, QUESTION), chat.say(second, QUESTION))
        # Each answer, after the day's first summary these people get (no Telegram).
        for lid in (first, second):
            assert _calls_in(chat.waha, lid) == ["start", "stop", "text", "text"]
        assert sum(text.startswith("Looking it up.") for text in chat.waha.texts) == 2


async def test_a_second_question_waits_its_turn_and_gets_its_own_sign(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, slow_model(0.1)) as chat:
        await asyncio.gather(chat.say(lid, QUESTION), chat.say(lid, "dan bulan lalu?"))
        # One person's messages run one at a time, so the signs never overlap.
        assert _calls_in(chat.waha, lid) == ["start", "stop", "text"] * 2


async def test_an_entry_gets_no_typing_sign(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        assert _calls_in(chat.waha, lid) == ["text"]


async def test_a_stranger_never_gets_a_typing_sign(databases: Databases) -> None:
    stranger = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(stranger, QUESTION)
        assert "start" not in _calls_in(chat.waha, stranger)


async def test_typing_stops_when_the_block_raises() -> None:
    waha = FakeWaha()
    with pytest.raises(RuntimeError):
        async with typing_in(gateway_for(waha), CHAT):
            await asyncio.sleep(0.01)  # time for the start to go out
            raise RuntimeError("the stream broke")
    assert _calls_in(waha, CHAT) == ["start", "stop"]


async def test_typing_stops_when_the_answer_is_cancelled() -> None:
    waha = FakeWaha()
    is_typing = asyncio.Event()

    async def asking() -> None:
        async with typing_in(gateway_for(waha), CHAT):
            is_typing.set()
            await asyncio.sleep(HANG_SECONDS)

    task = asyncio.create_task(asking())
    await is_typing.wait()
    await asyncio.sleep(0.01)  # time for the start to go out
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert _calls_in(waha, CHAT) == ["start", "stop"]
