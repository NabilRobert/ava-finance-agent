"""A person's own notices for the web's bell (D142, migration 0081).

`person_notices`: one row per thing Yosan tells one person on the web, such as a payment
approved or a plan about to end. A row keeps the notice's kind and its values, never a
finished sentence, so the web can say it in Indonesian, English or Japanese, whatever the
person's language is when they read it. It names a person but holds no entry, like
`payment_requests`, so it has no row security; it goes with its person (the foreign key
cascades).

`bell_marks`: how far each person has seen the bell, one row per person, made the first
time they open it. No row: they never opened it, and their bell starts when they joined.
"""

from sqlalchemy import Column, DateTime, ForeignKey, Index, String, Table, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB

from ava.database.schema import metadata

MAX_KIND_CHARS = 40  # the longest NoticeKind value, with room to spare
MAX_ONCE_KEY_CHARS = 120  # a caller's key: a uuid, a colon and a short word fit easily

person_notices = Table(
    "person_notices",
    metadata,
    Column("notice_id", Uuid, primary_key=True),
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    # A NoticeKind (ava/bell/kinds.py). Not checked by the database, so a session adding a
    # kind needs no migration; add_notice only takes the enum.
    Column("kind", String(MAX_KIND_CHARS), nullable=False),
    # The values the kind's words are filled with: {"plan": "pribadi", "ends_on": "2027-01-31"}.
    Column("notice_values", JSONB, nullable=False),
    # The caller's own name for this one notice; None: the caller needs no guard against
    # adding it twice. The same key for the same person is kept once, across restarts.
    Column("once_key", String(MAX_ONCE_KEY_CHARS), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    # None until the person opens the bell and sees it.
    Column("read_at", DateTime(timezone=True), nullable=True),
    Index("person_notices_newest", "user_id", "created_at"),
    Index(
        "person_notices_once",
        "user_id",
        "once_key",
        unique=True,
        postgresql_where=text("once_key IS NOT NULL"),
    ),
)

bell_marks = Table(
    "bell_marks",
    metadata,
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
    # The newest item the panel showed them; announcements up to it count as read.
    Column("seen_through", DateTime(timezone=True), nullable=False),
)
