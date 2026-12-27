"""WhatsApp's tables (D71, migration 0042): who a WhatsApp chat is, and the codes that connect one.

Identity tables, outside row-level security like `users`: Yosan reads them before it knows
whose request it is. Both go with the person (ON DELETE CASCADE). The phone number is kept
only when WhatsApp gives it, only once WhatsApp's clauses are accepted (D90), and no route
shows it to the admin.
"""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Table, Uuid

from ava.database.schema import metadata

WHATSAPP_ID_CHARS = 64  # a LID or `<number>@c.us` is far shorter
PHONE_CHARS = 20  # E.164 allows 15 digits


def _person_column() -> Column[object]:
    return Column(
        "user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )


whatsapp_accounts = Table(
    "whatsapp_accounts",
    metadata,
    _person_column(),
    # The LID; `<number>@c.us` only for rows from before a chat needed a LID (bug 125), which
    # the startup re-key moves onto their LID.
    Column("whatsapp_id", String(WHATSAPP_ID_CHARS), nullable=False, unique=True),
    Column("phone", String(PHONE_CHARS), nullable=True),
    Column("connected_at", DateTime(timezone=True), nullable=False),
    # For number-keyed rows only (migration 0068). When WAHA last answered without a LID to
    # move onto, so it is asked again a day later; null: not asked yet.
    Column("lid_asked_at", DateTime(timezone=True), nullable=True),
    # When the admin was told the row can't move: its number is on another account; null:
    # not told.
    Column("flagged_at", DateTime(timezone=True), nullable=True),
)

whatsapp_connect_codes = Table(
    "whatsapp_connect_codes",
    metadata,
    _person_column(),
    # SHA-256 of the 6-digit code; one live code per person, a new one replaces it.
    Column("code_hash", String(64), nullable=False, unique=True),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    # The WhatsApp that sent "HUBUNGKAN <code>" and still has to answer "YA".
    Column("claimed_by", String(WHATSAPP_ID_CHARS), nullable=True),
    # The WhatsApp clauses' version the connect question carried (D90): "ya" accepts it.
    Column("claimed_notice_version", Integer, nullable=True),
    # When the claiming chat said "YA" to an account that has another WhatsApp and no
    # Telegram: the move waits for that WhatsApp to send the same code (bug 138, move.py).
    # Null: no move is waiting.
    Column("move_held_at", DateTime(timezone=True), nullable=True),
)
