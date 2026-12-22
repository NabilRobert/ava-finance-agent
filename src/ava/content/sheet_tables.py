"""The Google Sheet's tables (A6a, D62, migration 0038): a person's connected sheet, their
live A1 code, and the write queue.

`sheet_connections` and `sheet_link_codes` are the person's own, behind row-level security,
and go with their user. The sheet's id is stored sealed with the person's data key, never in
the clear (src/ava/sheet/sealing.py). `sheet_updates` is the queue: times and an error kind
only, so it has no row-level security and the loop reads it without a scope.
"""

from enum import StrEnum

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Table,
    Uuid,
)

from ava.database.schema import metadata, stored_values


class SheetTheme(StrEnum):
    """The web's four themes (web/src/lib/preferences.ts); the sheet keeps its own copy."""

    MOT = "mot"
    DUN = "dun"
    DDO = "ddo"
    FF4 = "ff4"


class SheetLanguage(StrEnum):
    ID = "id"
    EN = "en"
    JA = "ja"


class SheetStatus(StrEnum):
    CONNECTED = "connected"
    LOST = "lost"  # Google said not found or read-only: writes stop until 🔁 Coba lagi
    PAUSED = "paused"  # Yosan's own mistake (400): writes stop and the admin is told


# The web's default theme, and the theme of a sheet connected on Telegram (design, section 2).
DEFAULT_THEME = SheetTheme.FF4


def _choice(enum_class: type[StrEnum], name: str, length: int) -> Enum:
    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=length,
        values_callable=stored_values,
    )


def _owner() -> Column[object]:
    return Column(
        "user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )


sheet_connections = Table(
    "sheet_connections",
    metadata,
    _owner(),
    Column("sealed_sheet_id", LargeBinary, nullable=False),
    Column("summary_tab_id", Integer, nullable=False),
    Column("holdings_tab_id", Integer, nullable=False),
    Column("theme", _choice(SheetTheme, "sheet_theme", 3), nullable=False),
    Column("language", _choice(SheetLanguage, "sheet_language", 2), nullable=False),
    Column("status", _choice(SheetStatus, "sheet_status", 10), nullable=False),
    Column("lost_reason", String(20), nullable=True),  # a SheetsError kind
    Column("connected_at", DateTime(timezone=True), nullable=False),
    Column("written_at", DateTime(timezone=True), nullable=True),
    Column("lost_at", DateTime(timezone=True), nullable=True),
    # A hash of the last write's requests: the same tabs again aren't sent (design, section 3).
    Column("written_hash", LargeBinary, nullable=True),
    # The loss told on Telegram (its lost_at): each loss is told once (migration 0040).
    Column("lost_told_at", DateTime(timezone=True), nullable=True),
    # The Catatan and Per bulan tabs (migration 0041): empty while off or not yet copied.
    Column("entries_tab_id", Integer, nullable=True),
    Column("monthly_tab_id", Integer, nullable=True),
    Column("entries_written_hash", LargeBinary, nullable=True),
)
# A replaced sheet starts without the old one's Catatan tabs: kept, every later write (the
# stopped line too) would name tabs the new sheet doesn't have, and Google refuses those.
NO_ENTRIES_TABS = {"entries_tab_id": None, "monthly_tab_id": None, "entries_written_hash": None}

sheet_link_codes = Table(
    "sheet_link_codes",
    metadata,
    _owner(),
    Column("code_hash", LargeBinary, nullable=False),  # keyed: the code itself is never kept
    Column("expires_at", DateTime(timezone=True), nullable=False),
)

sheet_updates = Table(
    "sheet_updates",
    metadata,
    _owner(),
    Column("due_at", DateTime(timezone=True), nullable=False),
    Column("first_change_at", DateTime(timezone=True), nullable=False),
    Column("tries", Integer, nullable=False),  # failures in a row; 0 while none
    Column("failing_since", DateTime(timezone=True), nullable=True),
    Column("last_error", String(20), nullable=True),  # a SheetsError kind
)
Index("sheet_updates_by_due", sheet_updates.c.due_at)
