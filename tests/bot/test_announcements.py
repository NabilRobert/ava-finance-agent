"""Telegram's announcement messages (bot/announcements.py, D142): the admin's title in bold
and their words; one a second; a chat gone for good is marked gone and the next person still
hears; a busy Telegram leaves it for the next round. Yosan and Telegram are faked."""

import uuid

import pytest
from aiogram.enums import MessageEntityType
from aiogram.types import MessageEntity

import bot.announcements as announcements
from ava_client.announcements import TelegramAnnouncementJson, ToldOutcome
from bot.announcement_lines import announcement_message
from bot.tell_terms import SECONDS_BETWEEN_SENDS

from ..support.telegram_errors import chat_not_found, too_many_requests

FIRST_CHAT, SECOND_CHAT = 1, 2
TOLD: list[tuple[str, ToldOutcome]] = []  # whom the fake Yosan was told of, and how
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
    due = (_due(FIRST_CHAT), _due(SECOND_CHAT))

    def __init__(self, _client: object) -> None:
        pass

    async def due_on_telegram(self) -> list[TelegramAnnouncementJson]:
        return list(self.due)

    async def told(self, _announcement_id: str, user_id: str, outcome: ToldOutcome) -> None:
        TOLD.append((user_id, outcome))


class FailingFirstChat:
    """Telegram, failing the first chat with `error` (None: every send goes)."""

    def __init__(self, error: Exception | None) -> None:
        self.error = error
        self.sent: list[tuple[int, str]] = []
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
        assert parse_mode is None
        self.sent.append((chat_id, text))
        self.entities += entities or []


async def _sleep(seconds: float) -> None:
    SLEPT.append(seconds)


@pytest.fixture(autouse=True)
def fake_yosan(monkeypatch: pytest.MonkeyPatch) -> None:
    TOLD.clear()
    SLEPT.clear()
    monkeypatch.setattr(announcements, "Announcements", FakeYosan)


def test_the_message_is_the_title_in_bold_then_the_words() -> None:
    text, entities = announcement_message("Fitur <baru>", "Coba *sekarang*.").render()
    assert text == "Fitur <baru>\n\nCoba *sekarang*."
    assert [(each.type, each.offset, each.length) for each in entities] == [
        (MessageEntityType.BOLD, 0, len("Fitur <baru>"))
    ]


async def test_each_person_is_sent_it_once_a_second_apart_and_marked_sent() -> None:
    telegram = FailingFirstChat(None)
    # The fakes stand in for aiogram's Bot and the AvaClient, which the loop only calls.
    delivered = await announcements.send_announcements(telegram, object(), _sleep)  # type: ignore[arg-type]
    assert [chat for chat, _text in telegram.sent] == [FIRST_CHAT, SECOND_CHAT]
    assert [each.type for each in telegram.entities] == [MessageEntityType.BOLD] * 2
    assert (delivered, SLEPT) == (2, [SECONDS_BETWEEN_SENDS])
    assert [outcome for _user, outcome in TOLD] == ["sent", "sent"]


async def test_a_chat_gone_for_good_is_marked_gone_and_the_next_person_still_hears() -> None:
    telegram = FailingFirstChat(chat_not_found(FIRST_CHAT))
    # As above: fakes for the Bot and the client.
    delivered = await announcements.send_announcements(telegram, object(), _sleep)  # type: ignore[arg-type]
    assert (delivered, [chat for chat, _text in telegram.sent]) == (1, [SECOND_CHAT])
    assert TOLD == [(FakeYosan.due[0]["user_id"], "gone"), (FakeYosan.due[1]["user_id"], "sent")]


async def test_a_busy_telegram_leaves_the_message_for_the_next_round() -> None:
    telegram = FailingFirstChat(too_many_requests(FIRST_CHAT))
    # As above: fakes for the Bot and the client.
    await announcements.send_announcements(telegram, object(), _sleep)  # type: ignore[arg-type]
    assert TOLD == [(FakeYosan.due[1]["user_id"], "sent")]
