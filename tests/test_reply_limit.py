"""The bot's reply cap (D67, src/bot/reply_limit.py): at most 1 new message a second in
one chat and 25 a second in total; edits don't count; Telegram's 429 is waited out."""

import asyncio
import time

import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import EditMessageText, SendMessage, TelegramMethod
from aiogram.types import Message

from bot.reply_limit import ReplyLimit

BUSY_MINUTE_CHATS = 200


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.waits: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


async def _send(limit: ReplyLimit, method: SendMessage | EditMessageText) -> None:
    async def make_request(_bot: Bot, _method: TelegramMethod[Message | bool]) -> None:
        return None

    await limit(make_request, None, method)  # type: ignore[arg-type]


def _message(chat_id: int) -> SendMessage:
    return SendMessage(chat_id=chat_id, text="hi")


async def test_200_replies_to_200_chats_go_out_within_about_10_seconds() -> None:
    clock = FakeClock()
    limit = ReplyLimit(clock=clock, sleep=clock.sleep)
    for chat_id in range(BUSY_MINUTE_CHATS):
        await _send(limit, _message(chat_id))
    assert clock.now - 1000.0 <= 8.0  # 200 at 25 a second


async def test_two_messages_to_one_chat_are_a_second_apart() -> None:
    clock = FakeClock()
    limit = ReplyLimit(clock=clock, sleep=clock.sleep)
    await _send(limit, _message(1))
    await _send(limit, _message(1))
    assert clock.waits == [1.0]


async def test_no_more_than_the_total_go_out_in_one_second() -> None:
    clock = FakeClock()
    limit = ReplyLimit(per_second=3, clock=clock, sleep=clock.sleep)
    for chat_id in range(4):
        await _send(limit, _message(chat_id))
    assert clock.waits == [1.0]


async def test_edits_that_stream_an_answer_do_not_count() -> None:
    clock = FakeClock()
    limit = ReplyLimit(per_second=1, clock=clock, sleep=clock.sleep)
    for _ in range(5):
        await _send(limit, EditMessageText(chat_id=1, message_id=1, text="..."))
    await _send(limit, _message(1))
    assert clock.waits == []


async def test_a_chat_at_its_limit_doesn_t_hold_up_another() -> None:
    """Real time: the first chat's second message waits a second; the other chat's
    message, sent meanwhile, goes out at once."""
    limit = ReplyLimit()
    finished: dict[str, float] = {}
    start = time.monotonic()

    async def send(name: str, chat_id: int) -> None:
        await _send(limit, _message(chat_id))
        finished[name] = time.monotonic() - start

    await send("first", 1)
    await asyncio.gather(send("second in chat 1", 1), send("chat 2", 2))
    assert finished["chat 2"] < 0.5
    assert finished["second in chat 1"] >= 0.9


async def test_telegram_s_slow_down_is_waited_out_and_sent_once_more() -> None:
    clock = FakeClock()
    limit = ReplyLimit(clock=clock, sleep=clock.sleep)
    attempts: list[float] = []

    async def make_request(_bot: Bot, method: TelegramMethod[Message]) -> None:
        attempts.append(clock.now)
        if len(attempts) == 1:
            raise TelegramRetryAfter(method, "Too Many Requests", retry_after=3)

    await limit(make_request, None, _message(1))  # type: ignore[arg-type]
    assert (len(attempts), clock.waits) == (2, [3.0])


async def test_a_second_slow_down_is_raised_rather_than_looped() -> None:
    clock = FakeClock()
    limit = ReplyLimit(clock=clock, sleep=clock.sleep)

    async def make_request(_bot: Bot, method: TelegramMethod[Message]) -> None:
        raise TelegramRetryAfter(method, "Too Many Requests", retry_after=1)

    with pytest.raises(TelegramRetryAfter):
        await limit(make_request, None, _message(1))  # type: ignore[arg-type]
