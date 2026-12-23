"""How a person signs in besides Telegram: their email, an optional password, and the
one-time codes that prove them (sign-up and sign-in plan, 2.2).

- account_emails: one verified email per account. `email` is kept as typed (trimmed) and
  is where codes go; `email_key` folds case and Gmail's aliases, so one inbox can't make
  two accounts. The password, when one is set, is an Argon2id hash; 5 wrong ones in 15
  minutes pause it. Deleting the account
  deletes the row (A8).
- email_codes: the 6-digit code mailed to an address, at most one per address. The
  address is kept only as a keyed hash, so a code asked for by someone who never accepts
  leaves no email behind. The code is a keyed hash too. A report pauses the address's
  codes for a day (`paused_until`, D97).
- email_code_reports: the one-time "Report it" token a code email carries (D97), kept as a
  keyed hash beside the address's keyed hash and the account the inbox is on; using it
  deletes it. Deleting the account deletes its tokens.
- chat_connect_codes: the one-time token behind "Connect Telegram" (t.me/<bot>?start=…)
  and later WhatsApp's code. A chat claims it, then confirms; only then is it linked.
"""

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Uuid,
    text,
)

from ava.database.schema import metadata

EMAIL_LENGTH = 254  # the longest address SMTP carries (RFC 5321)
KEYED_HASH_LENGTH = 64  # hex of an HMAC-SHA-256

account_emails = Table(
    "account_emails",
    metadata,
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
    Column("email", String(EMAIL_LENGTH), nullable=False),
    Column("email_key", String(EMAIL_LENGTH), nullable=False, unique=True),
    Column("verified_at", DateTime(timezone=True), nullable=False),
    Column("password_hash", String(200), nullable=True),
    Column("password_set_at", DateTime(timezone=True), nullable=True),
    # Wrong passwords in the current 15-minute window; the fifth pauses the password there.
    Column("password_failures", Integer, nullable=False, server_default=text("0")),
    Column("password_window_started_at", DateTime(timezone=True), nullable=True),
)

email_codes = Table(
    "email_codes",
    metadata,
    Column("address_hash", String(KEYED_HASH_LENGTH), primary_key=True),
    Column("code_hash", String(KEYED_HASH_LENGTH), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("tries_left", Integer, nullable=False),
    # The 3-codes-per-15-minutes window: when it started and how many were sent in it.
    Column("window_started_at", DateTime(timezone=True), nullable=False),
    Column("sent_in_window", Integer, nullable=False),
    # None while no report has paused this address; codes are not sent until then (D97).
    Column("paused_until", DateTime(timezone=True), nullable=True),
)

email_code_reports = Table(
    "email_code_reports",
    metadata,
    Column("token_hash", String(KEYED_HASH_LENGTH), primary_key=True),
    Column("address_hash", String(KEYED_HASH_LENGTH), nullable=False),
    # Who reported and hears the admin's decision: the account the inbox was on when the
    # email went. An inbox on no account gets no report link.
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)

chat_connect_codes = Table(
    "chat_connect_codes",
    metadata,
    Column("token_hash", String(KEYED_HASH_LENGTH), primary_key=True),
    Column(
        "user_id",
        Uuid,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    ),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    # Set when a chat opens the link: which Telegram account is asking to be connected.
    Column("claimed_by_telegram_id", BigInteger, nullable=True),
)
