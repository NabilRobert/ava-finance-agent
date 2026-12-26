"""The Ask conversation's store (D37): keeping, reading and forgetting a person's thread.

A thread is one person in one scope (personal, or their own thread inside a business),
and the same thread whether they write on Telegram or the web. Ava's routes keep an
exchange once she has replied (api/chat.py), and the web reads the thread back to show
it and to pick up what was said on Telegram (chat_read.py). What Ava remembers of it when
answering is src/ava/ask/chat_memory.py.

Each row's text is sealed with the person's own data key, bound to the row's id, so a
sealed body can't be moved onto another row and dies with the person's key.
"""

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import NotRequired, TypedDict

from pydantic import JsonValue
from sqlalchemy import ColumnElement, delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.chat_tables import ChatChannel, ChatKind, DraftOutcome, chat_messages
from ava.content.tables import ledger_entries
from ava.crypto import NONCE_BYTES, Sealed, open_sealed, owner_data_key, seal
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

MESSAGE_LIFETIME = timedelta(days=90)  # D37: long enough for Riwayat and memory
SEAL_CONTEXT_PREFIX = b"ava chat message "


@dataclass(frozen=True)
class Thread:
    user_id: uuid.UUID
    business_id: uuid.UUID | None

    def entries_owner(self) -> Owner:
        """Whose entries this thread talks about: the business's, or the person's own."""
        if self.business_id is not None:
            return Owner(kind=OwnerKind.BUSINESS, owner_id=self.business_id)
        return Owner(kind=OwnerKind.USER, owner_id=self.user_id)


class ExchangeBody(TypedDict, total=False):
    """What an exchange's sealed body holds: the person's words and Ava's reply."""

    text: str  # the question, or the message read as an entry
    answer: str  # a question's answer, as the person saw it
    entry_count: int  # how many entries the answer's totals cover, for its sources line
    reply: dict[str, object]  # an entry's: the draft route's answer (a draft, or why none)


@dataclass(frozen=True)
class Exchange:
    """The person's message and Ava's reply, as one row."""

    kind: ChatKind
    channel: ChatChannel
    body: ExchangeBody = field(default_factory=ExchangeBody)  # empty for a topic marker
    request_id: uuid.UUID | None = None
    draft_id: uuid.UUID | None = None
    outcome: DraftOutcome | None = None


def in_thread(thread: Thread) -> list[ColumnElement[bool]]:
    business = chat_messages.c.business_id
    is_scope = business.is_(None) if thread.business_id is None else business == thread.business_id
    return [chat_messages.c.user_id == thread.user_id, is_scope]


async def scope_to_thread(connection: AsyncConnection, thread: Thread) -> None:
    """Row-level security (D38): the thread's entries owner and the person whose thread it is."""
    await scope_to(connection, thread.entries_owner(), thread.user_id)


async def person_key(connection: AsyncConnection, master_key: bytes, user_id: uuid.UUID) -> bytes:
    """The person's own data key, the one their receipts use (D18)."""
    return await owner_data_key(
        connection, master_key, Owner(kind=OwnerKind.USER, owner_id=user_id)
    )


def seal_body(key: bytes, message_id: uuid.UUID, body: ExchangeBody) -> bytes:
    plaintext = json.dumps(body, ensure_ascii=False, default=str).encode()
    sealed = seal(key, plaintext, SEAL_CONTEXT_PREFIX + message_id.bytes)
    return sealed.nonce + sealed.ciphertext


def open_body(key: bytes, message_id: uuid.UUID, stored: bytes) -> dict[str, JsonValue]:
    """The body as sealed; read as plain JSON, as rows from older versions may hold other
    fields."""
    sealed = Sealed(stored[:NONCE_BYTES], stored[NONCE_BYTES:])
    opened: dict[str, JsonValue] = json.loads(
        open_sealed(key, sealed, SEAL_CONTEXT_PREFIX + message_id.bytes)
    )
    return opened


async def keep_exchange(
    connection: AsyncConnection,
    master_key: bytes,
    thread: Thread,
    exchange: Exchange,
    now: datetime,
) -> None:
    """Writes one exchange; a request that already wrote its exchange writes nothing."""
    await scope_to_thread(connection, thread)
    message_id = uuid.uuid4()
    sealed = None
    if exchange.body:
        key = await person_key(connection, master_key, thread.user_id)
        sealed = seal_body(key, message_id, exchange.body)
    await connection.execute(
        insert(chat_messages)
        .values(
            message_id=message_id,
            user_id=thread.user_id,
            business_id=thread.business_id,
            kind=exchange.kind,
            channel=exchange.channel,
            sealed_body=sealed,
            request_id=exchange.request_id,
            draft_id=exchange.draft_id,
            outcome=exchange.outcome,
            created_at=now,
        )
        .on_conflict_do_nothing(index_elements=[chat_messages.c.request_id])
    )


@dataclass(frozen=True)
class Saved:
    """What a saved draft became: its entry, and the request that saved it."""

    entry_id: uuid.UUID
    confirm_request_id: uuid.UUID | None = None


async def mark_draft(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    draft_id: uuid.UUID,
    outcome: DraftOutcome,
    saved: Saved | None = None,
) -> None:
    """Records what became of a draft shown in the thread: saved (with its entry and the
    request that saved it) or not."""
    await connection.execute(
        update(chat_messages)
        .where(chat_messages.c.user_id == user_id, chat_messages.c.draft_id == draft_id)
        .values(
            outcome=outcome,
            entry_id=saved.entry_id if saved else None,
            confirm_request_id=saved.confirm_request_id if saved else None,
        )
    )


class OutcomeEntry(TypedDict):
    """The entry a draft was saved as."""

    transaction_name: str
    amount_minor: int
    currency: str


class DraftOutcomeJson(TypedDict):
    """What became of a draft that is no longer waiting."""

    outcome: str  # saved or discarded
    entry: NotRequired[OutcomeEntry]  # saved, while the entry still exists


async def draft_outcome(
    connection: AsyncConnection, thread: Thread, draft_id: uuid.UUID
) -> DraftOutcomeJson | None:
    """What became of a draft that is no longer waiting, if the thread knows: saved (with the
    entry as it was saved, while it exists) or turned down. None for a draft it never saw."""
    await scope_to_thread(connection, thread)
    found = (
        await connection.execute(
            select(
                chat_messages.c.outcome,
                ledger_entries.c.transaction_name,
                ledger_entries.c.amount_minor,
                ledger_entries.c.currency,
            )
            .select_from(
                chat_messages.outerjoin(
                    ledger_entries, ledger_entries.c.entry_id == chat_messages.c.entry_id
                )
            )
            .where(*in_thread(thread), chat_messages.c.draft_id == draft_id)
        )
    ).first()
    if found is None or found.outcome in (None, DraftOutcome.PENDING):
        return None
    outcome: DraftOutcomeJson = {"outcome": str(found.outcome)}
    if found.transaction_name is not None:
        outcome["entry"] = {
            "transaction_name": found.transaction_name,
            "amount_minor": found.amount_minor,
            "currency": found.currency,
        }
    return outcome


async def forget_old_messages(connection: AsyncConnection, now: datetime) -> int:
    """Deletes every exchange older than 90 days (D37); returns how many."""
    result = await connection.execute(
        delete(chat_messages).where(chat_messages.c.created_at < now - MESSAGE_LIFETIME)
    )
    return result.rowcount
