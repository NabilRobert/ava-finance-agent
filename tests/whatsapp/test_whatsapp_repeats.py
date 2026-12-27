"""A WhatsApp message delivered again, by WAHA's retry or as a second copy (bug hunt 113):
its Ava requests carry the message's own idempotency key, so Ava answers with the first
result and the model isn't paid twice."""

from datetime import UTC, datetime

from whatsapp.answers import Question, answer
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import IncomingMessage

from ..conftest import Databases
from ..support.counted_ava import ANSWER, counted_ava
from ..support.whatsapp_fixtures import WEB_URL, FakeWaha, gateway_for
from ..support.whatsapp_people import ready_person

PHONE = "628120000021"
QUESTION = "berapa pengeluaranku buat kopi bulan ini?"  # goes to the model, not a fixed reply
MESSAGE = IncomingMessage(
    f"false_{PHONE}@c.us_3EB0C0FFEE", f"{PHONE}@c.us", "berapa?", datetime.now(UTC)
)


def test_a_message_has_the_same_key_on_every_delivery() -> None:
    again = IncomingMessage(MESSAGE.message_id, MESSAGE.chat_id, "berapa?", datetime.now(UTC))
    assert again.request_key("ask") == MESSAGE.request_key("ask")


def test_a_messages_draft_and_question_have_different_keys() -> None:
    assert MESSAGE.request_key("draft") != MESSAGE.request_key("ask")


def test_a_key_does_not_carry_the_chats_number() -> None:
    assert PHONE not in MESSAGE.request_key("ask")


async def test_a_repeated_question_gets_the_same_reply_and_runs_the_model_once(
    databases: Databases,
) -> None:
    user_id = await ready_person(databases.app, telegram_user_id=None)
    question = Question(QUESTION, MESSAGE.request_key("ask"), MESSAGE.chat_id)
    async with counted_ava(databases.app) as ava:
        context = ChatContext(ava.client, gateway_for(FakeWaha()), WEB_URL)
        first = await answer(context, str(user_id), question, Voice("id"))
        again = await answer(context, str(user_id), question, Voice("id"))
    assert ANSWER in first
    assert again == first
    assert ava.model_calls == ["answer"]
