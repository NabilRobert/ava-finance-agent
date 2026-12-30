"""The time zone a person's days follow until they set their own (D43). Its own module, so
the plans and the gates can read it without importing the approvals and deletion code."""

from typing import Final

# Telegram doesn't say where someone is. Ava reads rupiah, so its people start on
# Jakarta time; otherwise "today" would be yesterday before 07:00 there.
DEFAULT_TIME_ZONE: Final = "Asia/Jakarta"
