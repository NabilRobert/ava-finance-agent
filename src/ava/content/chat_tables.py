"""The Ask conversation's content table (D37): one row per exchange in a person's thread.

A thread is a person in a scope: their personal thread (business_id None), shared by
Telegram and the web, or their own thread inside one business. An exchange is the
person's message and Ava's reply, written together once Ava has replied: a `question`
and its answer, an `entry` and its draft card (or the note saying why there's none), or
a `topic` marker that starts Ava's memory afresh.

The text lives only in `sealed_body`, sealed with the person's own data key (D18), so
deleting them makes every copy in Ava unreadable (a backup keeps the key until it expires
within 7 days, D121). Rows go with the person or
the business (the foreign keys cascade) and after 90 days (src/ava/ask/chat.py). Content
only: nothing here reaches the metadata or the pipeline.

Kept apart from tables.py so the conversation can change without touching the others.
"""

from enum import StrEnum

from sqlalchemy import Column, DateTime, Enum, ForeignKey, Index, LargeBinary, Table, Uuid

from ava.database.schema import metadata, stored_values
from ava.metadata.vocabulary import ChatChannel  # the requests table names channels too

__all__ = ["ChatChannel", "ChatKind", "DraftOutcome", "chat_messages"]


class ChatKind(StrEnum):
    QUESTION = "question"
    ENTRY = "entry"
    TOPIC = "topic"


class DraftOutcome(StrEnum):
    PENDING = "pending"
    SAVED = "saved"
    DISCARDED = "discarded"


def _vocabulary(values: type[StrEnum], name: str) -> Enum:
    return Enum(
        values,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=stored_values,
    )


chat_messages = Table(
    "chat_messages",
    metadata,
    Column("message_id", Uuid, primary_key=True),
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column(
        "business_id",
        Uuid,
        ForeignKey("businesses.business_id", ondelete="CASCADE"),
        nullable=True,
    ),
    Column("kind", _vocabulary(ChatKind, "chat_kind"), nullable=False),
    Column("channel", _vocabulary(ChatChannel, "chat_channel"), nullable=False),
    Column("sealed_body", LargeBinary, nullable=True),  # None for a topic marker
    # The request that made the exchange: unique, so a repeated request writes nothing.
    Column("request_id", Uuid, nullable=True, unique=True),
    Column("draft_id", Uuid, nullable=True),
    Column("outcome", _vocabulary(DraftOutcome, "draft_outcome"), nullable=True),
    # The request that saved this message's draft (migration 0029), for Proses Yosan's stories.
    Column("confirm_request_id", Uuid, nullable=True),
    Column(
        "entry_id",
        Uuid,
        ForeignKey("ledger_entries.entry_id", ondelete="SET NULL"),
        nullable=True,
    ),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Index("chat_messages_thread", "user_id", "business_id", "created_at"),
    Index("chat_messages_draft", "draft_id"),
    # Deletes look rows up by these (migration 0044).
    Index("chat_messages_entry", "entry_id"),
    Index("chat_messages_business", "business_id"),
)
