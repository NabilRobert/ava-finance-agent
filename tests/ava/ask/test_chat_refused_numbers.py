"""A message refused for a card or account number leaves its words nowhere in the Ask thread.

The draft route refuses it and keeps nothing of it as a draft (drafts.py). The thread keeps
the exchange without its words, only the refusal, so the person still sees that a message
was sent and why nothing came of it (api/chat.py: keep_draft_exchange). An exchange kept
with its words before that is served without them (ask/chat_read.py).
"""

import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import select

from ava.ask.chat import Exchange, ExchangeBody, Thread, keep_exchange, open_body, person_key
from ava.content.chat_tables import ChatChannel, ChatKind, chat_messages

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers

CARD = "4111111111111111"  # a test card number that passes the Luhn check
MASTER_KEY = b"k" * 32  # the master key ava_client gives Yosan (support/ava_client.py)


async def _refused_message(databases: Databases, user_id: uuid.UUID) -> httpx.Response:
    """Sends a message with a card number on WhatsApp; returns the thread as served."""
    body = {"user_id": str(user_id), "text": f"kartu {CARD} 35rb", "channel": "whatsapp"}
    async with ava_client(databases.app) as client:
        refused = await client.post("/v1/entries/drafts", json=body, headers=headers())
        thread = await client.get("/v1/chat", params={"user_id": str(user_id)}, headers=headers())
    assert refused.json()["status"] == "sensitive_number"
    return thread


async def test_a_refused_card_number_message_is_shown_as_refused_without_its_words(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    served = await _refused_message(databases, me)
    [message] = served.json()["messages"]
    assert CARD not in served.text
    assert (message["kind"], message["reply"]["status"]) == ("entry", "sensitive_number")
    assert "text" not in message


async def test_a_refused_card_number_message_is_not_kept_in_the_sealed_thread(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    await _refused_message(databases, me)
    async with databases.owner.begin() as connection:
        row = (await connection.execute(select(chat_messages))).mappings().one()
        key = await person_key(connection, MASTER_KEY, me)
    opened = open_body(key, row["message_id"], row["sealed_body"])
    assert CARD not in str(opened)
    assert "text" not in opened


async def test_a_refused_message_kept_with_its_words_earlier_is_served_without_them(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    older: ExchangeBody = {"text": f"kartu {CARD} 35rb", "reply": {"status": "sensitive_number"}}
    exchange = Exchange(ChatKind.ENTRY, ChatChannel.WHATSAPP, older, uuid.uuid4())
    async with databases.app.begin() as connection:
        await keep_exchange(connection, MASTER_KEY, Thread(me, None), exchange, datetime.now(UTC))
    async with ava_client(databases.app) as client:
        thread = await client.get("/v1/chat", params={"user_id": str(me)}, headers=headers())
    assert thread.status_code == 200, thread.text
    assert CARD not in thread.text
    assert thread.json()["messages"][0]["reply"]["status"] == "sensitive_number"
