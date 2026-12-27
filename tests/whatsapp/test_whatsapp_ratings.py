"""👍 or 👎 sent right after an answer rates it (A7, D117), and never an older one: any other
message in between, an hour or a restart ends the chance, and the thumb is answered as a
message with no words is (D112)."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import httpx
import pytest
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import func, select, update

from ava.ask.prompts import SMALL_TALK_LINES
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.metadata.tables import feedback
from ava_client import AvaClient
from bot.lines_id import ID as BOT_ID
from whatsapp.gateway import IncomingMessage
from whatsapp.ratings import read_thumb
from whatsapp.recent_answers import RECENT_ANSWER_SECONDS, RecentAnswers

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid, new_message_id, text_event
from ..support.whatsapp_people import connected_person, ready_person
from ..support.whatsapp_talk import Talk, talk

QUESTION = "berapa pengeluaranku buat kopi bulan ini?"  # code doesn't read "kopi" (D125)
ANSWER = "Pengeluaranmu bulan ini belum ada."
NOT_READ = SMALL_TALK_LINES["no_words"]["id"]  # what a lone 👍 gets with nothing to rate
THANKS = BOT_ID.answer_rated


class CountedModel:
    """Answers every question the same way, and counts how often it was asked."""

    def __init__(self, answer: str = ANSWER) -> None:
        self.answer = answer
        self.calls = 0

    def model(self) -> FunctionModel:
        async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
            self.calls += 1
            yield self.answer

        return FunctionModel(stream_function=stream)


async def _ratings(databases: Databases) -> list[str]:
    async with databases.owner.connect() as connection:
        rows = await connection.execute(select(feedback.c.rating))
    return [str(rating) for (rating,) in rows.all()]


async def _answered(chat: Talk, lid: str) -> None:
    assert ANSWER in (await chat.say(lid, QUESTION))[-1]


@pytest.mark.parametrize(
    ("typed", "rating"),
    [
        ("👍", "up"),
        ("👎", "down"),
        ("👍🏽", "up"),
        ("👎🏿", "down"),
        (" 👍️ ", "up"),
        ("👍👍", "up"),
    ],
)
def test_a_message_that_is_only_a_thumb_is_a_rating(typed: str, rating: str) -> None:
    assert read_thumb(_message(typed)) == rating


@pytest.mark.parametrize(
    "typed", ["👍 makasih", "bagus 👍", "👍👎", "👌", "🙂", "bagus", "jelek", "", "🏽"]
)
def test_a_thumb_beside_anything_else_is_no_rating(typed: str) -> None:
    assert read_thumb(_message(typed)) is None


def test_a_photo_captioned_with_a_thumb_is_no_rating() -> None:
    assert read_thumb(_message("👍", has_media=True)) is None


def _message(text: str, has_media: bool = False) -> IncomingMessage:
    return IncomingMessage("id", new_lid(), text, datetime.now(UTC), has_media)


async def test_a_thumb_after_an_answer_is_kept_with_thanks_and_no_model_call(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    counted = CountedModel()
    async with talk(databases.app, counted.model()) as chat:
        await _answered(chat, lid)
        assert await chat.say(lid, "👍🏽") == [THANKS]
    assert await _ratings(databases) == ["up"]
    assert counted.calls == 1


async def test_a_later_thumb_replaces_the_first(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        await _answered(chat, lid)
        assert await chat.say(lid, "👍") == [THANKS]
        assert await chat.say(lid, "👎") == [THANKS]
    assert await _ratings(databases) == ["down"]


async def test_a_retried_thumb_rates_and_thanks_once(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    event = text_event(lid, "👍", message_id=new_message_id())
    async with talk(databases.app, CountedModel().model()) as chat:
        await _answered(chat, lid)
        assert [await chat.send(event), await chat.send(event)] == [[THANKS], []]
    assert await _ratings(databases) == ["up"]


async def test_a_thumb_with_no_answer_yet_gets_todays_reply(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        # Twice: the fixed reply to the first is no answer either, so the second rates nothing.
        assert [await chat.say(lid, "👍") for _ in range(2)] == [[NOT_READ], [NOT_READ]]
    assert await _ratings(databases) == []


def test_a_thumb_quoting_a_message_is_no_rating() -> None:
    quoting = IncomingMessage("id", new_lid(), "👍", datetime.now(UTC), is_quoting=True)
    assert read_thumb(quoting) is None


async def test_a_thumb_quoting_an_earlier_answer_rates_nothing(databases: Databases) -> None:
    """Bug 140: it rated the newest answer, though the person pointed at an older one."""
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        await _answered(chat, lid)
        await _answered(chat, lid)
        quoting = text_event(lid, "👍")
        quoting["payload"]["replyTo"] = {"id": "false_first_answer", "body": ANSWER}
        assert THANKS not in await chat.send(quoting)
    assert await _ratings(databases) == []


@pytest.mark.parametrize(
    "between",
    ["kopi 35rb", "25rb", "pengaturan", "ubah", "bantuan", "makasih", "HUBUNGKAN 123"],
)
async def test_any_message_in_between_ends_the_chance_to_rate(
    databases: Databases, between: str
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        await _answered(chat, lid)
        await chat.say(lid, between)
        assert THANKS not in await chat.say(lid, "👎")
    assert await _ratings(databases) == []


async def test_a_thumb_inside_a_sentence_rates_nothing(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        await _answered(chat, lid)
        assert THANKS not in await chat.say(lid, "👍 makasih ya")
    assert await _ratings(databases) == []


async def test_a_refused_question_leaves_nothing_to_rate_not_even_the_answer_before(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        await _answered(chat, lid)
        await _freeze(databases, user_id)
        assert await chat.say(lid, "berapa total kopi?") == [BOT_ID.frozen]
        assert THANKS not in await chat.say(lid, "👍")
    assert await _ratings(databases) == []


async def test_a_failed_answer_leaves_nothing_to_rate(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:  # its model fails
        await chat.say(lid, QUESTION)
        assert await chat.say(lid, "👎") == [NOT_READ]


async def test_an_ungrounded_answer_leaves_nothing_to_rate(databases: Databases) -> None:
    """It cites an entry Yosan never read, so Ava counts it as failed and keeps no rating."""
    _, lid = await connected_person(databases.app)
    invented = CountedModel(f"Kopi Rp35.000 [entry:{uuid.uuid4()}]")
    async with talk(databases.app, invented.model()) as chat:
        await chat.say(lid, QUESTION)
        assert await chat.say(lid, "👎") == [NOT_READ]


async def test_after_a_restart_a_thumb_rates_nothing(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        await _answered(chat, lid)
    async with talk(databases.app, CountedModel().model()) as restarted:
        assert await restarted.say(lid, "👍") == [NOT_READ]
    assert await _ratings(databases) == []


async def test_a_paused_person_is_told_so_and_their_thumb_is_not_kept(
    databases: Databases,
) -> None:
    """A rating records something new about them, which is what a Freeze pauses."""
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        await _answered(chat, lid)
        await _freeze(databases, user_id)
        assert await chat.say(lid, "👍") == [BOT_ID.frozen]
    assert await _ratings(databases) == []


async def test_a_chat_moved_to_another_account_never_rates_the_first_ones_answer(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app)
    other = await ready_person(databases.app, telegram_user_id=4343, username="budi")
    async with talk(databases.app, CountedModel().model()) as chat:
        await _answered(chat, lid)
        async with databases.owner.begin() as connection:
            await connection.execute(
                update(whatsapp_accounts)
                .where(whatsapp_accounts.c.user_id == user_id)
                .values(user_id=other)
            )
        assert THANKS not in await chat.say(lid, "👍")
    assert await _ratings(databases) == []


async def test_a_thumb_leaves_an_open_draft_open(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        await chat.say(lid, "kopi 35rb")
        await _answered(chat, lid)
        assert await chat.say(lid, "👍") == [THANKS]
        saved = await chat.say(lid, "ya")
    assert any(BOT_ID.saved_heading in reply for reply in saved)


async def test_ava_failing_says_the_rating_was_not_saved_and_a_second_thumb_works(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, lid = await connected_person(databases.app)
    real = AvaClient.call

    async def fail_to_rate(
        client: AvaClient, method: str, path: str, *, body: dict[str, object] | None = None
    ) -> httpx.Response:
        if path.endswith("/feedback"):
            return httpx.Response(500)
        return await real(client, method, path, body=body)

    async with talk(databases.app, CountedModel().model()) as chat:
        await _answered(chat, lid)
        with monkeypatch.context() as patch:
            patch.setattr(AvaClient, "call", fail_to_rate)
            failed = await chat.say(lid, "👍")
        assert await chat.say(lid, "👍") == [THANKS]
    assert failed == [BOT_ID.rating_failed]


async def test_a_thumb_after_the_answer_stopped_being_recent_rates_nothing(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("whatsapp.recent_answers.RECENT_ANSWER_SECONDS", 0)
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        await _answered(chat, lid)
        assert await chat.say(lid, "👍") == [NOT_READ]
    assert await _ratings(databases) == []


def test_an_answer_is_recent_for_an_hour() -> None:
    now = [0.0]
    answers = RecentAnswers(clock=lambda: now[0])
    answers.keep("rina", "request")
    now[0] = RECENT_ANSWER_SECONDS - 1
    assert answers.request_id_of("rina") == "request"
    now[0] = RECENT_ANSWER_SECONDS
    assert answers.request_id_of("rina") is None


def test_another_chats_thumb_finds_nothing_to_rate() -> None:
    answers = RecentAnswers()
    answers.keep("rina", str(uuid.uuid4()))
    assert answers.request_id_of("budi") is None


async def _freeze(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(frozen_at=func.now(), frozen_reason="asked")
        )
