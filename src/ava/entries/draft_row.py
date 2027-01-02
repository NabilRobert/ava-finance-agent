"""A draft as it is kept: its row, what the person changed on it, and how it reads with both.

The columns stay as Yosan read the message; the changes wait beside them until the person saves
(D20). draft_changes.py makes the changes, confirm.py saves the draft.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import date, time
from typing import TypedDict

from sqlalchemy import ColumnElement, RowMapping

from ava.content.chat_tables import ChatChannel
from ava.content.tables import entry_drafts
from ava.entries.draft_loan import LoanChoice
from ava.metadata.vocabulary import EntryDirection
from ava.request.gates import Admission


class StoredChanges(TypedDict, total=False):
    """A draft's `changes` column: only the fields the person changed, dates as ISO text."""

    transaction_name: str
    amount_minor: int
    category: str
    occurred_on: str  # "2026-12-16"
    occurred_time: str  # "19:30:00"
    direction: str  # "spending" or "income"
    loan_id: str  # which of several loans it pays (D162)
    loan_amount_minor: int  # how much the loan it pays goes down (D162), not the whole payment
    leaves_loan_alone: bool  # True: only the spending is saved, whatever loan it fits
    # Only while a bare amount waits for its name (D112, name_wait.py), never a change:
    # "25rb" was read as rupiah with no mark, so a yen-home person confirms it once named.
    is_currency_implied: bool
    answer_key: str  # the bare amount's idempotency key as kept, to update its kept answer
    # Set only when True: the amount came with a photo the front end keeps in memory until
    # it is named, so a front end that restarted meanwhile can tell the photo was lost.
    has_photo: bool


@dataclass(frozen=True)
class DraftChange:
    """What the person changed; None leaves a field as it was."""

    transaction_name: str | None = None
    amount_minor: int | None = None
    category: str | None = None
    occurred_on: date | None = None
    occurred_time: time | None = None
    direction: EntryDirection | None = None  # spending or income, flipped on the card
    loan_id: uuid.UUID | None = None  # the loan picked, when several fit (D162)
    loan_amount_minor: int | None = None  # how much the loan goes down (D162)
    leaves_loan_alone: bool | None = None  # True: only the spending; False: undoes that

    def as_json(self) -> StoredChanges:
        """The fields given, as the `changes` column keeps them (dates as ISO text)."""
        stored: StoredChanges = {}
        if self.transaction_name is not None:
            stored["transaction_name"] = self.transaction_name
        if self.amount_minor is not None:
            stored["amount_minor"] = self.amount_minor
        if self.category is not None:
            stored["category"] = self.category
        if self.occurred_on is not None:
            stored["occurred_on"] = self.occurred_on.isoformat()
        if self.occurred_time is not None:
            stored["occurred_time"] = self.occurred_time.isoformat()
        if self.direction is not None:
            stored["direction"] = self.direction
        if self.loan_id is not None:
            stored["loan_id"] = str(self.loan_id)
            stored["leaves_loan_alone"] = False  # picking a loan undoes "only the spending"
        if self.loan_amount_minor is not None:
            stored["loan_amount_minor"] = self.loan_amount_minor
        if self.leaves_loan_alone is not None:
            stored["leaves_loan_alone"] = self.leaves_loan_alone
        return stored

    @classmethod
    def from_json(cls, stored: StoredChanges | None) -> "DraftChange":
        stored = stored or {}
        day, clock = stored.get("occurred_on"), stored.get("occurred_time")
        direction, loan_id = stored.get("direction"), stored.get("loan_id")
        return cls(
            transaction_name=stored.get("transaction_name"),
            amount_minor=stored.get("amount_minor"),
            category=stored.get("category"),
            occurred_on=date.fromisoformat(day) if day else None,
            occurred_time=time.fromisoformat(clock) if clock else None,
            direction=EntryDirection(direction) if direction else None,
            loan_id=uuid.UUID(loan_id) if loan_id else None,
            loan_amount_minor=stored.get("loan_amount_minor"),
            leaves_loan_alone=stored.get("leaves_loan_alone"),
        )


@dataclass(frozen=True)
class DraftRow:
    """A row of `entry_drafts` as the person's changes are laid over it: the columns as Yosan
    read the message, and the waiting `changes`."""

    draft_id: uuid.UUID
    request_id: uuid.UUID  # the request that made it, graded when it's saved or dropped (D33)
    transaction_name: str
    amount_minor: int | None  # None while ambiguous: the person picks one of the choices
    amount_choices: list[int] | None  # None once the amount is sure
    currency: str
    direction: EntryDirection
    category: str | None  # None when nothing placed it
    occurred_on: date
    occurred_time: time | None  # None on drafts from before migration 0028
    source: ChatChannel | None  # where it was written (D63); None: not said
    changes: StoredChanges | None = None  # None until the person changes something
    is_category_guessed: bool = False  # the model's guess: kept, it is learned (D123)
    loan_ids: list[str] | None = None  # the loans its name fits (D162); None: made before those

    @property
    def loan_choice(self) -> LoanChoice:
        """Those loans, with what the person chose about them."""
        change = DraftChange.from_json(self.changes)
        return LoanChoice(
            [uuid.UUID(loan_id) for loan_id in self.loan_ids or []],
            change.loan_id,
            change.loan_amount_minor,
            change.leaves_loan_alone or False,
        )

    @classmethod
    def of(cls, row: RowMapping) -> "DraftRow":
        """The fields of a `select(entry_drafts)` row (or one shaped like it)."""
        return cls(
            draft_id=row["draft_id"],
            request_id=row["request_id"],
            transaction_name=row["transaction_name"],
            amount_minor=row["amount_minor"],
            amount_choices=row["amount_choices"],
            currency=row["currency"],
            direction=row["direction"],
            category=row["category"],
            occurred_on=row["occurred_on"],
            occurred_time=row["occurred_time"],
            source=row["source"],
            changes=row["changes"],
            is_category_guessed=row.get("is_category_guessed", False),
            loan_ids=row.get("loan_ids"),
        )


def with_changes(draft: DraftRow) -> DraftRow:
    """The draft as it reads now: as read, with the person's changes on top."""
    change = DraftChange.from_json(draft.changes)
    current = draft
    if change.transaction_name is not None:
        current = replace(current, transaction_name=change.transaction_name)
    if change.amount_minor is not None:
        current = replace(current, amount_minor=change.amount_minor)
    if change.category is not None:
        current = replace(current, category=change.category)
    if change.occurred_on is not None:
        current = replace(current, occurred_on=change.occurred_on)
    if change.occurred_time is not None:
        current = replace(current, occurred_time=change.occurred_time)
    if change.direction is not None:
        current = replace(current, direction=change.direction)
    return current


# The name of a draft still waiting for one (D112, entries/name_wait.py): a bare amount's.
# Never shown, changed or saved: only the next message's name finishes it.
AWAITING_NAME = ""


def named_condition() -> ColumnElement[bool]:
    """The WHERE condition for a draft that has its name: any but a waiting one."""
    return entry_drafts.c.transaction_name != AWAITING_NAME


def owns_draft(admission: Admission) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    """The WHERE conditions for a draft of this person's, in this scope (personal or the
    business's)."""
    business = entry_drafts.c.business_id
    return (
        entry_drafts.c.user_id == admission.user_id,
        business.is_(None) if admission.business_id is None else business == admission.business_id,
    )
