"""When people changed their Yosan username (D144, migration 0082).

`username_changes`: one row each time a username that was already set is changed, so Akun
can allow at most 3 in 30 days (ava/people/usernames.py) and a restart forgets nothing.
Setting the first one isn't a change. The rows go with their person (the foreign key
cascades) and hold no entry, so no row security, and they aren't exported: they say only
when, never which names.
"""

from sqlalchemy import Column, DateTime, ForeignKey, Index, Table, Uuid

from ava.database.schema import metadata

username_changes = Table(
    "username_changes",
    metadata,
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column("changed_at", DateTime(timezone=True), nullable=False),
    Index("username_changes_user", "user_id", "changed_at"),
)
