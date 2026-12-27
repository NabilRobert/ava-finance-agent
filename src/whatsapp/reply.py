"""What one message gets back: its texts, and the notices among them (bug 139).

The webhook sends the texts, and only once all of them went are the notices marked told
(due_notices.mark_told), so a reply that can't be sent loses none of them.
"""

from dataclasses import dataclass

from whatsapp.due_notices import OwedNotices


@dataclass(frozen=True)
class Reply:
    texts: list[str]
    owed: OwedNotices | None = None  # None: the texts carry no notice Ava kept
