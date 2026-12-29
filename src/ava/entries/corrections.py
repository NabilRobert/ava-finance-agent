"""What the person changed in a draft before saving it (D20), as the confirm applies it.

Corrections sent with the ✅ win over the changes already waiting on the draft
(draft_changes.py); confirm.py saves the result.
"""

from dataclasses import dataclass
from datetime import date, time

from ava.entries.draft_changes import DraftChange
from ava.metadata.vocabulary import EntryDirection


@dataclass(frozen=True)
class Corrections:
    """What the person changed before saving (✏️); None keeps the draft's value."""

    amount_minor: int | None = None
    transaction_name: str | None = None
    occurred_on: date | None = None
    category: str | None = None  # remembered for the owner's next entries (D31)
    occurred_time: time | None = None
    direction: EntryDirection | None = None  # only ever a waiting change (the card's flip)

    def any(self) -> bool:
        values = (
            self.amount_minor,
            self.transaction_name,
            self.occurred_on,
            self.category,
            self.occurred_time,
            self.direction,
        )
        return any(value is not None for value in values)

    def over(self, waiting: DraftChange) -> "Corrections":
        """These corrections on top of the draft's waiting changes."""

        return Corrections(
            given_or_kept(self.amount_minor, waiting.amount_minor),
            given_or_kept(self.transaction_name, waiting.transaction_name),
            given_or_kept(self.occurred_on, waiting.occurred_on),
            given_or_kept(self.category, waiting.category),
            given_or_kept(self.occurred_time, waiting.occurred_time),
            given_or_kept(self.direction, waiting.direction),
        )


def given_or_kept[T](given: T | None, kept: T | None) -> T | None:
    """The correction sent with the ✅ wins over the change waiting on the draft."""
    return given if given is not None else kept
