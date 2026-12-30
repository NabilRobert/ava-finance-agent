"""Reading the Ask thread back for the web (D37): the newest exchanges, or the ones after
a known one, each opened with its receipts and thumb.

Keeping, marking and forgetting exchanges, and the thread's scope and sealing, are in
chat.py beside this; GET /v1/chat (api/chat.py) calls `read_thread`.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import TypedDict

from pydantic import JsonValue
from sqlalchemy import ColumnElement, RowMapping, select, tuple_
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.answer_feedback import ratings_for
from ava.ask.chat import Thread, in_thread, open_body, person_key, scope_to_thread
from ava.ask.kind_line import is_kind_text
from ava.content.chat_tables import ChatChannel, ChatKind, DraftOutcome, chat_messages
from ava.entries.receipts import receipts_for
from ava.request.sensitive_names import SENSITIVE_NUMBER

MAX_LISTED_MESSAGES = 200  # the newest exchanges the web shows at once
THREAD_ORDER = (chat_messages.c.created_at, chat_messages.c.message_id)  # time, then id for ties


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
    # The answer is the whole kind text, by its own words, never by a stored mark (D156):
    # shown unrated (bug 251).
    is_kind_text: bool


def _drop_refused_words(body: dict[str, JsonValue]) -> None:
    """A message refused for a card or account number is kept without its words (api/chat.py:
    keep_draft_exchange); one kept before that still holds them, and isn't served."""
    reply = body.get("reply")
    if isinstance(reply, dict) and reply.get("status") == SENSITIVE_NUMBER:
        body.pop("text", None)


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
    _drop_refused_words(body)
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
        "is_kind_text": is_kind_text(str(body.get("answer") or "")),
    }
    # The body's own fields come first, and a field of the row's wins over one of its.
    return {**body, **shown}
