"""The Ask conversation's store (D37): keeping, reading and forgetting a person's thread.

A thread is one person in one scope (personal, or their own thread inside a business),
and the same thread whether they write on Telegram or the web. Ava's routes keep an
exchange once she has replied (api/chat.py), and the web reads the thread back to show
it and to pick up what was said on Telegram. What Ava remembers of it when answering is
src/ava/ask/chat_memory.py.

Each row's text is sealed with the person's own data key, bound to the row's id, so a
sealed body can't be moved onto another row and dies with the person's key.
"""

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import NotRequired, TypedDict

from pydantic import JsonValue
from sqlalchemy import ColumnElement, RowMapping, delete, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.answer_feedback import ratings_for
from ava.content.chat_tables import ChatChannel, ChatKind, DraftOutcome, chat_messages
from ava.content.tables import ledger_entries
from ava.crypto import NONCE_BYTES, Sealed, open_sealed, owner_data_key, seal
from ava.entries.receipts import receipts_for
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.owner_scope import scope_to

MESSAGE_LIFETIME = timedelta(days=90)  # D37: long enough for Riwayat and memory
MAX_LISTED_MESSAGES = 200  # the newest exchanges the web shows at once
SEAL_CONTEXT_PREFIX = b"ava chat message "
THREAD_ORDER = (chat_messages.c.created_at, chat_messages.c.message_id)  # time, then id for ties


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


async def _after_clause(
    connection: AsyncConnection, thread: Thread, after: uuid.UUID
) -> ColumnElement[bool] | None:
    """Rows newer than `after`, ordered by time then id; None if `after` isn't in the thread."""
    found = (
        await connection.execute(
            select(chat_messages.c.created_at, chat_messages.c.message_id).where(
                chat_messages.c.message_id == after, *in_thread(thread)
            )
        )
    ).first()
    if found is None:
        return None
    return tuple_(*THREAD_ORDER) > tuple_(found.created_at, found.message_id)


@dataclass(frozen=True)
class ChatRow:
    """A row of `chat_messages` as the thread shows it."""

    message_id: uuid.UUID
    kind: ChatKind
    channel: ChatChannel
    created_at: datetime
    request_id: uuid.UUID | None  # None for a topic marker, which no request wrote
    draft_id: uuid.UUID | None  # set when the exchange showed a draft
    outcome: DraftOutcome | None  # what became of that draft; None while there's none
    entry_id: uuid.UUID | None  # the entry a saved draft became
    sealed_body: bytes | None  # None for a topic marker, which has no words

    @classmethod
    def of(cls, row: RowMapping) -> "ChatRow":
        return cls(
            message_id=row["message_id"],
            kind=row["kind"],
            channel=row["channel"],
            created_at=row["created_at"],
            request_id=row["request_id"],
            draft_id=row["draft_id"],
            outcome=row["outcome"],
            entry_id=row["entry_id"],
            sealed_body=row["sealed_body"],
        )


class ChatMessage(TypedDict):
    """One exchange as the web shows it: the sealed body's fields, then these."""

    message_id: str
    kind: str
    channel: str
    created_at: str
    request_id: str | None
    draft_id: str | None
    outcome: str | None
    entry_id: str | None
    receipts: list[dict[str, object]]  # the saved entry's receipts (entries/receipts.py)
    rating: str | None  # the person's thumb on an answer, if any


async def _rows(
    connection: AsyncConnection, thread: Thread, after: uuid.UUID | None
) -> list[ChatRow]:
    """The newest exchanges; or, after a known one, the next ones in order, so a page that
    polls never skips any however many came in meanwhile."""
    query = select(chat_messages).where(*in_thread(thread)).limit(MAX_LISTED_MESSAGES)
    newer = await _after_clause(connection, thread, after) if after is not None else None
    if newer is not None:
        oldest_first = query.where(newer).order_by(*THREAD_ORDER)
        found = (await connection.execute(oldest_first)).mappings().all()
        return [ChatRow.of(row) for row in found]
    newest_first = query.order_by(*(column.desc() for column in THREAD_ORDER))
    found = (await connection.execute(newest_first)).mappings().all()
    return [ChatRow.of(row) for row in reversed(found)]


async def read_thread(
    connection: AsyncConnection, master_key: bytes, thread: Thread, after: uuid.UUID | None
) -> list[dict[str, object]]:
    """Exchanges of the thread, oldest first, opened (see `_rows` for which): each a
    ChatMessage with its body's fields in front."""
    await scope_to_thread(connection, thread)
    rows = await _rows(connection, thread, after)
    if not rows:
        return []
    key = await person_key(connection, master_key, thread.user_id)
    entry_ids = [row.entry_id for row in rows if row.entry_id is not None]
    receipts = await receipts_for(connection, thread.entries_owner(), entry_ids)
    asked = [row.request_id for row in rows if row.kind == ChatKind.QUESTION]
    ratings = await ratings_for(connection, [request_id for request_id in asked if request_id])
    return [_shown(row, key, receipts, ratings) for row in rows]


def _shown(
    row: ChatRow,
    key: bytes,
    receipts: dict[uuid.UUID, list[dict[str, object]]],
    ratings: dict[uuid.UUID, str],
) -> dict[str, object]:
    body = open_body(key, row.message_id, row.sealed_body) if row.sealed_body else {}
    entry_id = row.entry_id
    shown: ChatMessage = {
        "message_id": str(row.message_id),
        "kind": str(row.kind),
        "channel": str(row.channel),
        "created_at": row.created_at.isoformat(),
        "request_id": str(row.request_id) if row.request_id else None,
        "draft_id": str(row.draft_id) if row.draft_id else None,
        "outcome": str(row.outcome) if row.outcome else None,
        "entry_id": str(entry_id) if entry_id else None,
        "receipts": receipts.get(entry_id, []) if entry_id else [],
        "rating": ratings.get(row.request_id) if row.request_id else None,
    }
    # The body's own fields come first, and a field of the row's wins over one of its.
    return {**body, **shown}


async def forget_old_messages(connection: AsyncConnection, now: datetime) -> int:
    """Deletes every exchange older than 90 days (D37); returns how many."""
    result = await connection.execute(
        delete(chat_messages).where(chat_messages.c.created_at < now - MESSAGE_LIFETIME)
    )
    return result.rowcount
