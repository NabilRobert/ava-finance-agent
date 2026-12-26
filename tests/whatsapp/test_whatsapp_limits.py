"""WhatsApp's own pace (D70): replies wait under 20 a minute, everyone together, a second
apart in one chat, one chat gets at most half the minute, and busy chats leave a few places
for a new chat's first reply; strangers get half too, not the bot's Telegram numbers (D67)."""

import asyncio
import contextlib

import httpx
import pytest

from ava_client import AvaClient
from whatsapp import webhook
from whatsapp.context import ChatContext
from whatsapp.gateway import Sender
from whatsapp.limits import (
    ALL_STRANGERS,
    CHAT_SHARE_PER_MINUTE,
    CHAT_WINDOW_SECONDS,
    REPLIES_PER_MINUTE,
    ChatLimits,
    ReplyPace,
)

from ..support.ava_client import CALLER_KEY
from ..support.whatsapp_fixtures import FakeWaha, gateway_for

# A flood that just fits one chat's share of the minute: the minute's windows run on real
# time, so one more would make the test wait a real minute.
FLOOD_REPLIES = CHAT_SHARE_PER_MINUTE


class Waited(Exception):
    """Stops the pace's wait, so the test sees how long it would have slept."""


class FakeClock:
    """The per-chat windows' clock: a sleep moves it on and lets other tasks run."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.waits: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds
        await asyncio.sleep(0)


def _chat(number: int) -> str:
    return f"chat-{number}@lid"


async def _reply(pace: ReplyPace, chat_id: str) -> None:
    """One reply that is a whole turn, as most are."""
    await pace.wait_for_room(chat_id, pace.is_first_turn(chat_id))


async def test_replies_under_the_pace_go_at_once() -> None:
    pace = ReplyPace()
    for number in range(REPLIES_PER_MINUTE):
        await _reply(pace, _chat(number))


async def test_the_reply_past_the_pace_waits_for_the_minute_to_open() -> None:
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        raise Waited

    pace = ReplyPace(sleep=sleep)
    for number in range(REPLIES_PER_MINUTE):
        await _reply(pace, _chat(number))
    with pytest.raises(Waited):
        await _reply(pace, _chat(REPLIES_PER_MINUTE))
    assert 55 < waits[0] <= 60


async def test_replies_to_one_chat_go_a_second_apart() -> None:
    clock = FakeClock()
    pace = ReplyPace(sleep=clock.sleep, clock=clock)
    for _ in range(3):
        await _reply(pace, _chat(1))
    assert clock.waits == [CHAT_WINDOW_SECONDS, CHAT_WINDOW_SECONDS]


async def test_one_chats_flood_does_not_hold_up_another_chats_reply() -> None:
    """The flooding chat's replies go a second apart, so the other chat's reply, written
    meanwhile, goes out next rather than after the whole flood (which, past the shared
    minute, meant waiting about 60 s)."""
    clock = FakeClock()
    pace = ReplyPace(sleep=clock.sleep, clock=clock)
    sent: list[str] = []

    async def flood() -> None:
        for _ in range(FLOOD_REPLIES):
            await _reply(pace, _chat(1))
            sent.append("flood")

    async def other() -> None:
        await _reply(pace, _chat(2))
        sent.append("other")

    await asyncio.gather(flood(), other())
    assert sent.index("other") <= 1
    assert max(clock.waits) <= CHAT_WINDOW_SECONDS


async def test_a_chat_past_its_share_of_the_minute_waits_and_another_chat_goes_at_once() -> None:
    """One chat replying a second apart can't fill the shared minute and hold up everyone
    else for about 40 s (bug hunt 115)."""
    clock = FakeClock()
    refused: list[str] = []

    async def sleep(seconds: float) -> None:
        if seconds > CHAT_WINDOW_SECONDS:  # a wait for a minute's window, not the second's
            refused.append("waited")
            raise Waited
        await clock.sleep(seconds)

    pace = ReplyPace(sleep=sleep, clock=clock)
    for _ in range(CHAT_SHARE_PER_MINUTE):
        await _reply(pace, _chat(1))
    with pytest.raises(Waited):
        await _reply(pace, _chat(1))  # past its share: waits for its own minute
    await _reply(pace, _chat(2))  # the shared minute still has room
    assert refused == ["waited"]


def _pace_that_refuses_a_minutes_wait() -> ReplyPace:
    clock = FakeClock()

    async def sleep(seconds: float) -> None:
        if seconds > CHAT_WINDOW_SECONDS:  # a wait for a minute's window, not the second's
            raise Waited
        await clock.sleep(seconds)

    return ReplyPace(sleep=sleep, clock=clock)


async def _send_until_each_share_is_used(pace: ReplyPace, busy_chats: int) -> None:
    for number in range(busy_chats):
        with contextlib.suppress(Waited):  # each sends until its share is used
            for _ in range(CHAT_SHARE_PER_MINUTE):
                await _reply(pace, _chat(number))


@pytest.mark.parametrize("busy_chats", [2, 4])
async def test_busy_chats_together_leave_room_and_a_new_chat_still_gets_a_reply(
    busy_chats: int,
) -> None:
    """Two chats at their full share used to fill the minute between them, so everyone else
    waited for it (bug 127). Their later replies leave the minute's last places to first
    turns, however many chats are busy."""
    pace = _pace_that_refuses_a_minutes_wait()
    await _send_until_each_share_is_used(pace, busy_chats)
    await _reply(pace, _chat(busy_chats))  # goes at once: no Waited


async def test_a_new_chats_whole_first_turn_uses_the_kept_places() -> None:
    """A first turn of two replies (an answer and its warning) used to send its first and
    hold the second for a minute behind busy chats: only a turn's first reply counted as
    first (review of #132)."""
    pace = _pace_that_refuses_a_minutes_wait()
    await _send_until_each_share_is_used(pace, 2)
    newcomer = _chat(2)
    is_first_turn = pace.is_first_turn(newcomer)
    for _ in range(2):
        await pace.wait_for_room(newcomer, is_first_turn)  # both go at once: no Waited


async def test_the_webhook_sends_a_new_chats_whole_first_turn_behind_busy_chats() -> None:
    """The service decides "first turn" once, before the turn's replies (webhook.send_replies)."""
    pace = _pace_that_refuses_a_minutes_wait()
    await _send_until_each_share_is_used(pace, 2)
    waha = FakeWaha()
    async with httpx.AsyncClient() as http:
        context = ChatContext(
            AvaClient(http, CALLER_KEY, "whatsapp"),
            gateway_for(waha),
            "http://web",
            limits=ChatLimits(replies=pace),
        )
        newcomer = _chat(2)
        await webhook.send_replies(context, Sender(newcomer, None, newcomer), ["answer", "warning"])
    assert waha.texts == ["answer", "warning"]


def test_the_hours_too_many_notice_is_kept_while_the_strangers_share_is_full() -> None:
    limits = ChatLimits()
    strangers = limits.strangers
    for _ in range(REPLIES_PER_MINUTE // 2):
        strangers.limiter.hit(strangers.all_newcomers, "all")

    is_sent_while_full = limits.may_say_too_many("guesser@lid")
    strangers.limiter.clear(strangers.all_newcomers, "all")

    assert not is_sent_while_full
    assert limits.may_say_too_many("guesser@lid")


def test_a_sent_too_many_notice_takes_a_place_in_the_strangers_share() -> None:
    limits = ChatLimits()
    strangers = limits.strangers
    for _ in range(REPLIES_PER_MINUTE // 2 - 1):
        strangers.limiter.hit(strangers.all_newcomers, "all")

    assert limits.may_say_too_many("guesser@lid")
    assert not strangers.limiter.test(strangers.all_newcomers, "all")


def test_strangers_together_get_half_of_whatsapps_pace() -> None:
    strangers = ChatLimits().strangers
    allowed = [
        strangers.may_reply(f"stranger-{number}@lid") for number in range(REPLIES_PER_MINUTE)
    ]
    assert strangers.all_newcomers == ALL_STRANGERS
    assert allowed.count(True) == REPLIES_PER_MINUTE // 2
