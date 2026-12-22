"""The answer cache's two content tables (phase 4, "Answer cache"). Content only: the pipeline
sees a request's `cache_hit`, never these rows.

- owner_data_versions: a counter per owner that a database trigger raises whenever one of the
  owner's entries or attachments is added, changed or removed (migration 0010). No Python code
  has to remember to bump it, so a new way of editing entries can't leave the cache stale.
- answer_cache: a grounded answer, kept under a hash of (context, the owner's today, their data
  version, the cleaned-up question) until it expires. The question itself is not stored.

Kept apart from tables.py so the answer cache can change without touching the other tables.
"""

from sqlalchemy import BigInteger, Column, DateTime, Enum, PrimaryKeyConstraint, String, Table, Uuid
from sqlalchemy.dialects.postgresql import JSONB

from ava.content.tables import owner_keys
from ava.database.schema import metadata

CACHE_KEY_LENGTH = 64  # a SHA-256 hex digest


def _owner_kind_column() -> Column[str]:
    """The same owner kind, and the same CHECK, as every other owner-keyed content table."""
    owner_kind = owner_keys.c.owner_kind.type
    assert isinstance(owner_kind, Enum)
    # SQLAlchemy leaves copy() untyped; a copy because a type with a CHECK binds to one table.
    return Column("owner_kind", owner_kind.copy(), nullable=False)  # pyright: ignore[reportUnknownMemberType]


owner_data_versions = Table(
    "owner_data_versions",
    metadata,
    _owner_kind_column(),
    Column("owner_id", Uuid, nullable=False),
    Column("version", BigInteger, nullable=False),
    PrimaryKeyConstraint("owner_kind", "owner_id"),
)

answer_cache = Table(
    "answer_cache",
    metadata,
    _owner_kind_column(),
    Column("owner_id", Uuid, nullable=False),
    Column("cache_key", String(CACHE_KEY_LENGTH), nullable=False),
    # The `done` event as first sent: answer, citations, photos.
    Column("response", JSONB, nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    PrimaryKeyConstraint("owner_kind", "owner_id", "cache_key"),
)
