"""A frozen reply naming the deletion day counts once it was sent (src/bot/told_days.py, bug
269): on Telegram here, on WhatsApp in tests/whatsapp/test_whatsapp_told_days.py."""

from collections.abc import AsyncGenerator
from datetime import date
from pathlib import Path

import httpx
import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramNetworkError
from aiogram.methods import TelegramMethod

from ava.request.json_types import JsonObject
from ava_client import AvaClient
from bot.frozen import InChat, read_frozen
from bot.told_days import tell_sent, watching_replies

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.days_told import days_told_to
from ..support.unpaid_refusal import UNPAID_REFUSAL

DELETED_ON = date(2027, 4, 7)
TELEGRAM = InChat("id", "telegram")


@pytest.fixture
async def frozen(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as talk:
        await talk.agree_and_set_up()
        refusal: JsonObject = {**UNPAID_REFUSAL, "user_id": str(await talk.user_id())}

        async def refuses(*_: object, **__: object) -> JsonObject:
            return refusal

        monkeypatch.setattr(AvaClient, "draft", refuses)
        yield talk


async def test_the_day_counts_once_the_frozen_reply_was_sent(frozen: Conversation) -> None:
    await frozen.person.say("kopi 35rb")
    assert await days_told_to(frozen.databases, await frozen.user_id()) == [DELETED_ON]


async def test_a_reply_telegram_never_took_tells_nothing(
    frozen: Conversation, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def lost(_bot: Bot, method: TelegramMethod[object], **_: object) -> object:
        raise TelegramNetworkError(method, "no connection")

    monkeypatch.setattr(frozen.session, "make_request", lost)
    with pytest.raises(TelegramNetworkError):
        await frozen.person.say("kopi 35rb")
    assert await days_told_to(frozen.databases, await frozen.user_id()) == []


def _ava(calls: list[httpx.Request], status: int = 204) -> AvaClient:
    def answer(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(status)

    transport = httpx.MockTransport(answer)
    http = httpx.AsyncClient(transport=transport, base_url="http://ava")
    return AvaClient(http, "key", "telegram")


def _written_line() -> str:
    frozen = read_frozen(UNPAID_REFUSAL)
    assert frozen is not None
    return frozen.line(TELEGRAM)


async def test_only_the_text_that_holds_the_line_reports_it_and_once() -> None:
    calls: list[httpx.Request] = []
    ava = _ava(calls)
    with watching_replies():
        line = _written_line()
        await tell_sent(ava, "Halo!")
        assert calls == []
        await tell_sent(ava, f"Ditemani dulu, ya.\n\n{line}")
        await tell_sent(ava, line)
    assert [call.url.path for call in calls] == ["/v1/deletion-day/told"]


async def test_a_line_written_for_one_message_is_never_reported_for_the_next() -> None:
    calls: list[httpx.Request] = []
    with watching_replies():
        line = _written_line()
    with watching_replies():
        await tell_sent(_ava(calls), line)
    await tell_sent(_ava(calls), line)
    assert calls == []


async def test_yosan_not_answering_never_fails_the_reply() -> None:
    calls: list[httpx.Request] = []
    with watching_replies():
        await tell_sent(_ava(calls, status=500), _written_line())
    assert len(calls) == 1


async def test_a_reply_without_a_day_reports_nothing() -> None:
    calls: list[httpx.Request] = []
    with watching_replies():
        frozen = read_frozen({**UNPAID_REFUSAL, "deleted_on": None})
        assert frozen is not None
        await tell_sent(_ava(calls), frozen.line(TELEGRAM))
    assert calls == []
