"""Which tip a person was shown under a saved entry, and on which of their days (D152,
migration 0086).

`chat_tips`: one row per day a tip was shown, in either chat. The key (user_id, shown_on)
is the "at most one a day" rule itself: a second save the same day, even at the same
moment, inserts nothing and gets no tip. The rows go with their person (the foreign key
cascades) and hold no entry, so no row security, and they aren't exported: like the
username changes, they say only when, never what was said.
"""

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    PrimaryKeyConstraint,
    Table,
    Uuid,
)

from ava.database.schema import metadata, stored_values
from ava.entries.chat_tip_kinds import ChatTip

TIP_NAME_LENGTH = 20  # the longest name, "change_category", with room to spare

# Stored as text with a check, as the other tables keep their word sets.
_TIP = Enum(
    ChatTip,
    name="chat_tip",
    native_enum=False,
    create_constraint=True,
    length=TIP_NAME_LENGTH,
    values_callable=stored_values,
)

chat_tips = Table(
    "chat_tips",
    metadata,
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column("shown_on", Date, nullable=False),  # the person's own day, in their time zone
    Column("tip", _TIP, nullable=False),
    Column("shown_at", DateTime(timezone=True), nullable=False),
    PrimaryKeyConstraint("user_id", "shown_on", name="chat_tips_pkey"),
)
