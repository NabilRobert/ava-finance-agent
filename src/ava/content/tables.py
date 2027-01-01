"""Ava's content tables. Only Ava's own login may read them; the pipeline's can't.

- users, businesses, memberships: who may act for whom (I1-I3, G3, G4). A
  user arriving from Telegram is known by their Telegram id (D21) and is let
  in on accepting (open sign-up, 2.2). Their Telegram name is kept to show
  back to them (D36).
- join_requests: what a business's owner needs to recognise a joining member
  (their Telegram name), kept only until the owner decides. A new business
  waits for the admin (D23).
- business_invites: the hash of each invite link's token, never the token.
- ledger_entries: Ava's own entries (D17), money out or in.
- entry_drafts: a message read into an entry, waiting for the person's ✅
  (D20); confirming moves it into ledger_entries.
- owner_keys: one data key per owner, wrapped by Ava's master key. Deleting
  the row makes every file of that owner in Ava unreadable (A8); a backup keeps
  the row until it expires within 7 days (D121).
- attachments: encrypted files, linked to an entry.
- idempotency_keys: the first result of each request, returned on a repeat (I5).
- pending_deletions: owners who asked to be deleted, with the end of their
  grace period (phase 4, section 7).
"""

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    PrimaryKeyConstraint,
    String,
    Table,
    Text,
    Time,
    Uuid,
    false,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB

from ava.content.chat_tables import ChatChannel
from ava.database.schema import metadata, stored_values
from ava.metadata.vocabulary import (
    ApprovalStatus,
    DocumentType,
    EntryDirection,
    OwnerKind,
    TaughtBy,
)
from ava.parsing.amount import Currency

MEMBER_ROLES = ("owner", "member")
FROZEN_REASON_MAX = 200  # the admin's reason for a Freeze (D102); migration 0063


def _approval_status() -> Enum:
    return Enum(
        ApprovalStatus,
        name="approval_status",
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=stored_values,
    )


def _source() -> Enum:
    """Where an entry was written (D63): the channel names the Ask thread uses (D37)."""
    return Enum(
        ChatChannel,
        name="entry_source",
        native_enum=False,
        create_constraint=True,
        length=10,
        values_callable=stored_values,
    )


def _direction() -> Enum:
    return Enum(
        EntryDirection,
        name="entry_direction",
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=stored_values,
    )


def _taught_by() -> Enum:
    return Enum(
        TaughtBy,
        name="taught_by",
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=stored_values,
    )


def owner_kind_column() -> Enum:
    return Enum(
        OwnerKind,
        name="content_owner_kind",
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=stored_values,
    )


users = Table(
    "users",
    metadata,
    Column("user_id", Uuid, primary_key=True),
    # Dates like "today" are worked out in the owner's zone (phase 4, answer cache).
    Column("time_zone", String(64), nullable=False, server_default="UTC"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    # The Telegram account this user is (D21); None for people made another way (tests, runs).
    Column("telegram_user_id", BigInteger, nullable=True, unique=True),
    Column(
        "approval_status",
        _approval_status(),
        nullable=False,
        server_default=ApprovalStatus.APPROVED.value,
    ),
    # Their Telegram name and @username, as Telegram last gave them (D36): shown back to
    # them on the web. Refreshed at every bot message and sign-in; cleared on decline;
    # gone with the row when they're deleted.
    Column("display_name", String(200), nullable=True),
    Column("username", String(64), nullable=True),
    # The currency their plain digits are read in (D39); a change affects new entries only.
    Column(
        "home_currency",
        Enum(
            Currency,
            name="home_currency",
            native_enum=False,
            create_constraint=True,
            length=3,
            values_callable=stored_values,
        ),
        nullable=False,
        server_default=Currency.IDR.value,
    ),
    # The daily summary (D42): Telegram's language for them, kept so a night-time message is
    # in their words; whether they get it, when, and the day the last one covered.
    Column("language", String(2), nullable=True),
    Column("summary_enabled", Boolean, nullable=False, server_default=true()),
    Column("summary_time", Time, nullable=False, server_default=text("'00:01'")),
    Column("summary_sent_for", Date, nullable=True),
    # The first setup after approval (D43): when it was answered or skipped, and whether the
    # language was picked there (then Telegram's code never overwrites it).
    Column("setup_done_at", DateTime(timezone=True), nullable=True),
    Column("language_chosen", Boolean, nullable=False, server_default=false()),
    # "Sign out everywhere": a web session that signed in before this moment no longer works.
    Column("sessions_valid_after", DateTime(timezone=True), nullable=True),
    # When a password reset or change is owed to a WhatsApp-only person, who hears it with
    # their next reply since Yosan never writes first there (D92). None when nothing is owed.
    Column("password_notice_due_at", DateTime(timezone=True), nullable=True),
    # The admin's Freeze, at the person's request (D102, agreement v8): when it began, and
    # the admin's own words for why, never shown to the person. Both None while not frozen.
    Column("frozen_at", DateTime(timezone=True), nullable=True),
    Column("frozen_reason", String(FROZEN_REASON_MAX), nullable=True),
    # D160: an account there at the January deploy (migration 0095). Never pays, and is never
    # reminded, frozen or deleted for not paying.
    Column("is_test_user", Boolean, nullable=False, server_default=false()),
    # D160: a returning person's free month ended this day, the day before their identifier
    # matched the free-month list (plans/free_month_list.py). None: a full month.
    Column("free_month_ends_on", Date, nullable=True),
    # D161: the admin gave them their free month (plans/free_month_again.py), so no identifier
    # they connect later cuts it, whatever the free-month list says.
    Column("is_free_month_given", Boolean, nullable=False, server_default=false()),
    # A Freeze or Unfreeze a WhatsApp-only person hasn't heard of, since when (D117): set
    # while what they were last told is no longer true. None when nothing is owed.
    Column("freeze_notice_due_at", DateTime(timezone=True), nullable=True),
    # The first web sign-in since a WhatsApp-only person was last told of one (D117); only
    # the time, never the browser. None when nothing is owed.
    Column("signin_notice_due_at", DateTime(timezone=True), nullable=True),
    # When an email was last added or changed for a WhatsApp-only person who wasn't told yet
    # (bug 138b); only the time. None when nothing is owed.
    Column("email_notice_due_at", DateTime(timezone=True), nullable=True),
    # When a pending email sign-up with no chat was cancelled (bugs 111, 112): its email is
    # gone already, and the daily purge deletes the row. None for every other account.
    Column("signup_cancelled_at", DateTime(timezone=True), nullable=True),
    # A changed agreement told once in chat (D106): the newest version this person was told
    # about (None: never), and one waiting for a WhatsApp-only person's next reply (None:
    # nothing waits).
    Column("terms_told_version", Integer, nullable=True),
    Column("terms_notice_queued_version", Integer, nullable=True),
    # Their username in Yosan (D144, migration 0082; rules in ava/people/usernames.py), and
    # when a chat last asked them to set one. Both None: not set yet, never asked.
    Column("yosan_username", String(20), nullable=True),
    Column("username_asked_at", DateTime(timezone=True), nullable=True),
    CheckConstraint(
        "frozen_reason IS NULL OR frozen_at IS NOT NULL", name="users_frozen_reason_needs_freeze"
    ),
    CheckConstraint(
        "yosan_username ~ '^[a-z][a-z0-9._]{2,19}$'", name="users_yosan_username_format"
    ),
)
# One username per person whatever its case (D144).
Index("users_yosan_username", func.lower(users.c.yosan_username), unique=True)

businesses = Table(
    "businesses",
    metadata,
    Column("business_id", Uuid, primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("name", String(100), nullable=True),  # None for businesses made before names (tests)
    Column(
        "approval_status",
        _approval_status(),
        nullable=False,
        server_default=ApprovalStatus.APPROVED.value,
    ),
)

memberships = Table(
    "memberships",
    metadata,
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column(
        "business_id",
        Uuid,
        ForeignKey("businesses.business_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "role", Enum(*MEMBER_ROLES, name="member_role", native_enum=False, create_constraint=True)
    ),
    Column(
        "approval_status",
        _approval_status(),
        nullable=False,
        server_default=ApprovalStatus.APPROVED.value,
    ),
    PrimaryKeyConstraint("user_id", "business_id"),
    Index("memberships_business", "business_id"),  # deletes look rows up by it (migration 0044)
)

# The web sign-in link the bot sends on /web (D30): at most one per person, replaced by
# each new link and deleted when used, so a link works once.
web_signin_tokens = Table(
    "web_signin_tokens",
    metadata,
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
    # SHA-256 of the link's token: a leaked table can't be turned back into links.
    Column("token_hash", String(64), nullable=False, unique=True),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    # The link's second half, the 6-digit code shown under it in the chat (keyed hash), and
    # the wrong codes left before the link dies.
    Column("code_hash", String(64), nullable=False),
    Column("tries_left", Integer, nullable=False),
)

# Words a person (or business) taught Ava by changing a draft's category (D31):
# "avengers" -> Hiburan. They win over the starter word lists and the model next time.
category_words = Table(
    "category_words",
    metadata,
    Column("owner_kind", owner_kind_column(), primary_key=True),
    Column("owner_id", Uuid, primary_key=True),
    Column("word", String(40), primary_key=True),
    Column("category", String(40), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    # D123: a correction, or a model's guess the person kept (migration 0075).
    Column("taught_by", _taught_by(), nullable=False, server_default=TaughtBy.CORRECTION.value),
)

# Words 3 or more different people filed under the same built-in spending category
# (D81): no owner, rebuilt daily from category_words by src/ava/entries/shared_words.py.
shared_category_words = Table(
    "shared_category_words",
    metadata,
    Column("word", String(40), primary_key=True),
    Column("category", String(40), nullable=False),
    Column("people", Integer, nullable=False),
    Column("built_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("people >= 3", name="shared_by_three_or_more"),
)

business_invites = Table(
    "business_invites",
    metadata,
    # SHA-256 of the link's token: a leaked table can't be turned back into links.
    Column("token_hash", String(64), primary_key=True),
    Column(
        "business_id",
        Uuid,
        ForeignKey("businesses.business_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("created_by", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Index("business_invites_business", "business_id"),  # migration 0043
    Index("business_invites_creator", "created_by"),  # deletes look rows up by it (migration 0044)
)

join_requests = Table(
    "join_requests",
    metadata,
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column(
        "business_id",
        Uuid,
        ForeignKey("businesses.business_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("display_name", String(200), nullable=False),
    Column("username", String(64), nullable=True),
    Column("requested_at", DateTime(timezone=True), nullable=False),
    PrimaryKeyConstraint("user_id", "business_id"),
    Index("join_requests_business", "business_id"),  # deletes look rows up by it (migration 0044)
)

ledger_entries = Table(
    "ledger_entries",
    metadata,
    Column("entry_id", Uuid, primary_key=True),
    Column("user_id", Uuid, nullable=True),
    Column("business_id", Uuid, nullable=True),
    Column("transaction_name", String(200), nullable=False),
    # Whole rupiah or yen; cents only for currencies that have them (D39): Rp25.000 is 25000.
    Column("amount_minor", BigInteger, nullable=False),
    Column("currency", String(3), nullable=False),
    Column("occurred_on", Date, nullable=False),
    # The time of day, in the person's own time (migration 0028); empty on older entries.
    Column("occurred_time", Time, nullable=True),
    Column("direction", _direction(), nullable=False, server_default=EntryDirection.SPENDING.value),
    Column("category", String(40), nullable=True),  # the parser's category, e.g. "Makan"
    # When it was saved and last changed (migration 0024). Entries from before have no
    # saved_at; edited_at stays empty until the first change.
    Column("saved_at", DateTime(timezone=True), nullable=True, server_default=func.now()),
    Column("edited_at", DateTime(timezone=True), nullable=True),
    # Where it was written, from the draft (D63, migration 0041); empty on older entries.
    Column("source", _source(), nullable=True),
    CheckConstraint("(user_id IS NULL) != (business_id IS NULL)", name="entry_has_one_owner"),
    # Each owner's entries by day (migration 0042): without them every lookup read the table.
    Index("ledger_entries_user_day", "user_id", "occurred_on"),
    Index("ledger_entries_business_day", "business_id", "occurred_on"),
)

entry_drafts = Table(
    "entry_drafts",
    metadata,
    Column("draft_id", Uuid, primary_key=True),
    Column("request_id", Uuid, nullable=False),
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column(
        "business_id",
        Uuid,
        ForeignKey("businesses.business_id", ondelete="CASCADE"),
        nullable=True,
    ),
    Column("transaction_name", String(200), nullable=False),
    # Whole rupiah or yen; cents only for currencies that have them (D39). None while the
    # amount is ambiguous: the person picks one of `amount_choices`.
    Column("amount_minor", BigInteger, nullable=True),
    Column("amount_choices", JSONB, nullable=True),
    Column("currency", String(3), nullable=False),
    Column("direction", _direction(), nullable=False),
    Column("category", String(40), nullable=True),
    Column("occurred_on", Date, nullable=False),
    Column("occurred_time", Time, nullable=True),
    # The person's changes before ✅ (migration 0028); the columns above stay as read.
    Column("changes", JSONB, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("source", _source(), nullable=True),  # D63: carried to the entry
    # D123: the category is the model's guess, so keeping it teaches Yosan (migration 0075).
    Column("is_category_guessed", Boolean, nullable=False, server_default=false()),
    # D162: the loans the draft's name fits, as ids (migration 0100). One is lowered when the
    # draft is saved; of several, the person picks. No foreign key: a loan deleted meanwhile
    # keeps its id here, so saving can say it was left alone.
    Column("loan_ids", JSONB, nullable=True),
    # Each owner's drafts, as ledger_entries' policy reads them (migration 0043).
    Index("entry_drafts_user", "user_id", "business_id"),
    Index("entry_drafts_business", "business_id"),
)

owner_keys = Table(
    "owner_keys",
    metadata,
    Column("owner_kind", owner_kind_column(), nullable=False),
    Column("owner_id", Uuid, nullable=False),
    Column("wrapped_key", LargeBinary, nullable=False),
    PrimaryKeyConstraint("owner_kind", "owner_id"),
)

attachments = Table(
    "attachments",
    metadata,
    Column("attachment_id", Uuid, primary_key=True),
    Column("request_id", Uuid, nullable=False),
    Column(
        "entry_id", Uuid, ForeignKey("ledger_entries.entry_id", ondelete="CASCADE"), nullable=False
    ),
    Column("owner_kind", owner_kind_column(), nullable=False),
    Column("owner_id", Uuid, nullable=False),
    Column(
        "document_type",
        Enum(
            DocumentType,
            name="attachment_document_type",
            native_enum=False,
            create_constraint=True,
            length=40,
            values_callable=stored_values,
        ),
        nullable=False,
    ),
    Column("media_type", String(40), nullable=False),
    Column("size_bytes", Integer, nullable=False),
    # The sealed bytes are on the server's disk, named by attachment_id (D18).
    Column("created_at", DateTime(timezone=True), nullable=False),
    Index("attachments_owner", "owner_kind", "owner_id", "created_at"),  # migration 0043
    Index("attachments_entry", "entry_id"),  # deletes look rows up by it (migration 0044)
)

idempotency_keys = Table(
    "idempotency_keys",
    metadata,
    Column("idempotency_key", String(200), primary_key=True),
    Column("request_id", Uuid, nullable=False),
    Column("response", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

pending_deletions = Table(
    "pending_deletions",
    metadata,
    Column("owner_kind", owner_kind_column(), nullable=False),
    Column("owner_id", Uuid, nullable=False),
    Column("requested_at", DateTime(timezone=True), nullable=False),
    Column("delete_after", DateTime(timezone=True), nullable=False),
    # Who asked (D91): Unblock and the admin's Undo cancel only what they made.
    Column("requested_by", String(16), nullable=False, server_default="person"),
    PrimaryKeyConstraint("owner_kind", "owner_id"),
    CheckConstraint("requested_by IN ('person', 'admin', 'block')", name="requested_by"),
)

# Unused since D124 (the help tool reads whole pages); kept one release, then dropped.
help_chunks = Table(
    "help_chunks",
    metadata,
    Column("chunk_id", Uuid, primary_key=True),
    # personal or business: each context has its own help (A5, A6).
    Column("context", String(20), nullable=False),
    Column("heading_path", String(300), nullable=False),
    Column("body", Text, nullable=False),
    # No fixed size: the embedding model is configuration (D15). A few hundred
    # chunks need no index; an exact search is fast enough.
    Column("embedding", Vector(), nullable=False),
)

# Money spent on model calls, per day. Holds no owner, so deleting a person
# can't make spending disappear from the cap (N1).
model_spend = Table(
    "model_spend",
    metadata,
    Column("day", Date, primary_key=True),
    Column("spent_microusd", BigInteger, nullable=False),
)
