"""A caller's own idempotency key (bug hunt 113): the same key again gets the first result
from Ava, with no second categoriser or model call. Without one each call is a new request,
as the bot's are."""

import uuid

from ava_client import AvaClient, JsonObject

from ..conftest import Databases
from ..support.counted_ava import ANSWER, counted_ava
from ..support.whatsapp_people import ready_person

QUESTION = "berapa pengeluaranku buat kopi bulan ini?"  # goes to the model, not a fixed reply
UNKNOWN_NAME_ENTRY = "zxqv 20rb"  # a name no word list knows, so the categoriser is asked
CHANNEL = "whatsapp"  # in the Ask thread, so a second question is a follow-up, not a cache hit


async def _asked(client: AvaClient, user_id: uuid.UUID, key: str | None) -> list[JsonObject]:
    events = client.ask(str(user_id), QUESTION, channel=CHANNEL, idempotency_key=key)
    return [event async for event in events]


async def test_a_draft_sent_again_with_its_key_gets_the_first_draft_without_a_second_guess(
    databases: Databases,
) -> None:
    user_id = await ready_person(databases.app, telegram_user_id=None)
    async with counted_ava(databases.app) as ava:
        first = await ava.client.draft(str(user_id), UNKNOWN_NAME_ENTRY, idempotency_key="k1")
        again = await ava.client.draft(str(user_id), UNKNOWN_NAME_ENTRY, idempotency_key="k1")
    assert first["status"] == "draft"
    assert again == first
    assert ava.categoriser.asked == ["zxqv"]


async def test_drafts_sent_without_a_key_are_each_read_anew(databases: Databases) -> None:
    user_id = await ready_person(databases.app, telegram_user_id=None)
    async with counted_ava(databases.app) as ava:
        first = await ava.client.draft(str(user_id), UNKNOWN_NAME_ENTRY)
        again = await ava.client.draft(str(user_id), UNKNOWN_NAME_ENTRY)
    assert first["draft_id"] != again["draft_id"]
    assert len(ava.categoriser.asked) == 2


async def test_a_question_sent_again_with_its_key_gets_the_first_answer_without_the_model(
    databases: Databases,
) -> None:
    user_id = await ready_person(databases.app, telegram_user_id=None)
    async with counted_ava(databases.app) as ava:
        first = await _asked(ava.client, user_id, "k1")
        again = await _asked(ava.client, user_id, "k1")
    assert ava.model_calls == ["answer"]
    assert again == [first[-1]]  # the first answer's done event alone
    assert again[0]["answer"] == ANSWER


async def test_questions_sent_with_different_keys_each_run_the_model(databases: Databases) -> None:
    user_id = await ready_person(databases.app, telegram_user_id=None)
    async with counted_ava(databases.app) as ava:
        await _asked(ava.client, user_id, "k1")
        await _asked(ava.client, user_id, "k2")
    assert ava.model_calls == ["answer", "answer"]
