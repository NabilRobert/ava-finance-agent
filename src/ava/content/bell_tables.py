"""A person's own notices for the web's bell (D142, migration 0081).

`person_notices`: one row per thing Yosan tells one person on the web, such as a payment
approved or a plan about to end. A row keeps the notice's kind and its values, never a
finished sentence, so the web can say it in Indonesian, English or Japanese, whatever the
person's language is when they read it. It names a person but holds no entry, like
`payment_requests`, so it has no row security; it goes with its person (the foreign key
cascades).

`announcements`: what the admin writes to everyone, in Indonesian and optionally English and
Japanese, a draft until published. `announcement_deliveries`: one row per person a big or
maintenance announcement goes to in chat, kept so a restart sends nobody twice.

`bell_marks`: how far each person has seen the bell, one row per person, made the first
time they open it. No row: they never opened it, and their bell starts when they joined.
"""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Table,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from ava.bell.vocabulary import MAX_BODY_CHARS, MAX_TITLE_CHARS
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

announcements = Table(
    "announcements",
    metadata,
    Column("announcement_id", Uuid, primary_key=True),
    Column("kind", String(20), nullable=False),  # an AnnouncementKind
    Column("title_id", String(MAX_TITLE_CHARS), nullable=False),
    Column("body_id", String(MAX_BODY_CHARS), nullable=False),
    # English and Japanese: None when not written; a title and its body come together.
    Column("title_en", String(MAX_TITLE_CHARS), nullable=True),
    Column("body_en", String(MAX_BODY_CHARS), nullable=True),
    Column("title_ja", String(MAX_TITLE_CHARS), nullable=True),
    Column("body_ja", String(MAX_BODY_CHARS), nullable=True),
    # When a maintenance notice ends by itself; None for the other kinds.
    Column("ends_at", DateTime(timezone=True), nullable=True),
    # The admin who wrote it; None once their account is gone.
    Column("created_by", Uuid, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("published_at", DateTime(timezone=True), nullable=True),  # None: a draft
    Column("taken_down_at", DateTime(timezone=True), nullable=True),  # None: still up
    CheckConstraint("kind IN ('small', 'big', 'maintenance')", name="announcement_kind"),
    CheckConstraint("(title_en IS NULL) = (body_en IS NULL)", name="announcement_en_whole"),
    CheckConstraint("(title_ja IS NULL) = (body_ja IS NULL)", name="announcement_ja_whole"),
    CheckConstraint(
        "(kind = 'maintenance') = (ends_at IS NOT NULL)", name="announcement_maintenance_ends"
    ),
    Index("announcements_newest", "created_at"),
)

announcement_deliveries = Table(
    "announcement_deliveries",
    metadata,
    Column(
        "announcement_id",
        Uuid,
        ForeignKey("announcements.announcement_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
    Column("channel", String(10), nullable=False),  # a ChatChannel, chosen when queued
    Column("queued_at", DateTime(timezone=True), nullable=False),
    Column("told_at", DateTime(timezone=True), nullable=True),  # None: not sent yet
    Column("outcome", String(10), nullable=True),  # a DeliveryOutcome; None until told
    CheckConstraint("channel IN ('telegram', 'whatsapp')", name="delivery_channel"),
    CheckConstraint("outcome IN ('sent', 'gone')", name="delivery_outcome"),
    CheckConstraint("(told_at IS NULL) = (outcome IS NULL)", name="delivery_told_whole"),
    Index(
        "announcement_deliveries_waiting",
        "channel",
        "user_id",
        postgresql_where=text("told_at IS NULL"),
    ),
)
