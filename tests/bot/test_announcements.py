"""Telegram's announcement messages (bot/announcements.py, D142): the admin's title in bold
and their words; one a second; each person claimed before their message goes, so Yosan
failing afterwards sends nobody a second copy; a chat gone for good is marked gone and the
next person still hears; Telegram saying slow down or refusing the bot gives the message back
and ends the round; a send that may have gone keeps its claim. Yosan and Telegram are faked."""

import uuid
from typing import ClassVar

import pytest
from aiogram.enums import MessageEntityType
from aiogram.types import MessageEntity

import bot.announcements as announcements
from ava.bell.vocabulary import MAX_BODY_CHARS, MAX_TITLE_CHARS
from ava.request.request_fields import MAX_MESSAGE_CHARS
from ava_client.announcements import TelegramAnnouncementJson
from bot.announcement_lines import announcement_message
from bot.tell_terms import SECONDS_BETWEEN_SENDS

from ..support.telegram_errors import (
    chat_not_found,
    network_drop,
    token_revoked,
    too_many_requests,
)

FIRST_CHAT, SECOND_CHAT = 1, 2
SLEPT: list[float] = []


def _due(telegram_user_id: int) -> TelegramAnnouncementJson:
    return {
        "announcement_id": str(uuid.uuid4()),
        "kind": "big",
        "language": "id",
        "title": "Pemeliharaan malam ini",
        "body": "Yosan istirahat 30 menit.",
        "user_id": str(uuid.uuid4()),
        "telegram_user_id": telegram_user_id,
    }


class FakeYosan:
    """Yosan's claims, kept across rounds. With `is_failing_after_claim`, every call after a
    claim fails, as if Yosan went away mid-round."""

    waiting: ClassVar[list[TelegramAnnouncementJson]] = []
    claimed: ClassVar[set[str]] = set()
    marked_gone: ClassVar[set[str]] = set()
    is_failing_after_claim: ClassVar[bool] = False

    def __init__(self, _client: object) -> None:
        pass

    async def due_on_telegram(self) -> list[TelegramAnnouncementJson]:
        return [each for each in self.waiting if each["user_id"] not in self.claimed]

    async def claim(self, _announcement_id: str, user_id: str) -> bool:
        if user_id in self.claimed:
            return False
        self.claimed.add(user_id)
        return True

    async def gone(self, _announcement_id: str, user_id: str) -> None:
        self._fail_if_asked()
        self.marked_gone.add(user_id)

    async def give_back(self, _announcement_id: str, user_id: str) -> None:
        self._fail_if_asked()
        self.claimed.discard(user_id)

    def _fail_if_asked(self) -> None:
        if self.is_failing_after_claim:
            raise ConnectionError("Yosan can't be reached")


class FailingFirstChat:
    """Telegram, failing the first chat with `error` (None: every send goes)."""

    def __init__(self, error: Exception | None) -> None:
        self.error = error
        self.sent: list[int] = []
        self.entities: list[MessageEntity] = []

    async def send_message(
        self,
        chat_id: int,
        text: str,
        entities: list[MessageEntity] | None = None,
        parse_mode: str | None = None,  # as_kwargs sends None, so entities alone format it
    ) -> None:
        if chat_id == FIRST_CHAT and self.error is not None:
            raise self.error
        assert parse_mode is None and text
        self.sent.append(chat_id)
        self.entities += entities or []


async def _sleep(seconds: float) -> None:
    SLEPT.append(seconds)


async def _round(telegram: FailingFirstChat) -> int:
    # The fakes stand in for aiogram's Bot and the AvaClient, which the loop only calls.
    return await announcements.send_announcements(telegram, object(), _sleep)  # type: ignore[arg-type]


@pytest.fixture(autouse=True)
def fake_yosan(monkeypatch: pytest.MonkeyPatch) -> None:
    SLEPT.clear()
    FakeYosan.waiting = [_due(FIRST_CHAT), _due(SECOND_CHAT)]
    FakeYosan.claimed, FakeYosan.marked_gone = set(), set()
    FakeYosan.is_failing_after_claim = False
    monkeypatch.setattr(announcements, "Announcements", FakeYosan)


def _telegram_length(text: str) -> int:
    """Telegram counts a message in UTF-16 units: an emoji outside the BMP is two."""
    return len(text.encode("utf-16-le")) // 2


def test_a_title_and_body_at_their_limits_fit_one_telegram_message() -> None:
    # The worst case: every character an emoji. TelegramBadRequest marks a person gone, so a
    # message too long to send would mark everyone gone; the limits must rule it out.
    widest = "\N{GRINNING FACE}"
    text, _ = announcement_message(widest * MAX_TITLE_CHARS, widest * MAX_BODY_CHARS).render()
    assert _telegram_length(text) <= MAX_MESSAGE_CHARS


def _user(index: int) -> str:
    return FakeYosan.waiting[index]["user_id"]


def test_the_message_is_the_title_in_bold_then_the_words() -> None:
    text, entities = announcement_message("Fitur <baru>", "Coba *sekarang*.").render()
    assert text == "Fitur <baru>\n\nCoba *sekarang*."
    assert [(each.type, each.offset, each.length) for each in entities] == [
        (MessageEntityType.BOLD, 0, len("Fitur <baru>"))
    ]


async def test_each_person_is_claimed_then_sent_it_once_a_second_apart() -> None:
    telegram = FailingFirstChat(None)
    delivered = await _round(telegram)
    assert telegram.sent == [FIRST_CHAT, SECOND_CHAT]
    assert [each.type for each in telegram.entities] == [MessageEntityType.BOLD] * 2
    assert (delivered, SLEPT) == (2, [SECONDS_BETWEEN_SENDS])
    assert FakeYosan.claimed == {_user(0), _user(1)}


async def test_yosan_failing_after_the_send_never_sends_a_second_copy() -> None:
    telegram = FailingFirstChat(None)
    FakeYosan.is_failing_after_claim = True
    for _ in range(3):
        await _round(telegram)
    assert telegram.sent == [FIRST_CHAT, SECOND_CHAT]


async def test_a_chat_gone_for_good_is_marked_gone_and_the_next_person_still_hears() -> None:
    telegram = FailingFirstChat(chat_not_found(FIRST_CHAT))
    delivered = await _round(telegram)
    assert (delivered, telegram.sent) == (1, [SECOND_CHAT])
    assert FakeYosan.marked_gone == {_user(0)}


@pytest.mark.parametrize("error", [too_many_requests(FIRST_CHAT), token_revoked(FIRST_CHAT)])
async def test_slow_down_or_a_revoked_token_gives_the_message_back_and_ends_the_round(
    error: Exception,
) -> None:
    telegram = FailingFirstChat(error)
    delivered = await _round(telegram)
    assert (delivered, telegram.sent, SLEPT) == (0, [], [])
    assert FakeYosan.claimed == set()  # both wait for the next round


async def test_a_send_that_may_have_gone_keeps_its_claim_and_ends_the_round() -> None:
    telegram = FailingFirstChat(network_drop(FIRST_CHAT))
    await _round(telegram)
    assert (telegram.sent, FakeYosan.claimed) == ([], {_user(0)})
    await _round(telegram)  # the next round goes on with the second person only
    assert telegram.sent == [SECOND_CHAT]
