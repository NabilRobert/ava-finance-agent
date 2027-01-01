"""A draft changed before it's saved: its name, amount, category, day or time (D20).

Changing doesn't save. The change waits in the draft's `changes` column and the draft comes
back as it now reads, with its ✅ again, so every entry is confirmed as it will be kept: a
category tapped on Telegram, an amount typed, a date fixed on the web. The draft's own
columns stay as Yosan read the message, so the grade of the reading (D33) still compares
what was read with what was kept; confirm.py applies the changes when the person saves.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, time
from typing import Literal, NotRequired, TypedDict

from pydantic import JsonValue, TypeAdapter
from sqlalchemy import ColumnElement, RowMapping, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.chat_tables import ChatChannel
from ava.content.tables import entry_drafts
from ava.database.owner_scope import scope_to
from ava.entries.categories import Entry as CategoryEntry
from ava.entries.categories import category_without_model
from ava.entries.custom_categories import choices_for
from ava.entries.draft_loan import LoanChoice, LoanOnDraft, Payment, find_loans, loan_on_draft
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection
from ava.parsing.amount import Currency
from ava.parsing.home_currency import MAX_ENTRY_BY_CURRENCY
from ava.parsing.keywords import DEFAULT_SPENDING_CATEGORY
from ava.request.gates import Admission
from ava.request.owners import owner_of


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


class ShownDraft(LoanOnDraft):
    """A draft as the front ends show it, with its ✅ / ✏️ buttons and the loan it pays."""

    status: Literal["draft", "choose_amount"]  # choose_amount: no amount is sure yet
    draft_id: str
    transaction_name: str
    amount_minor: int | None  # None while the person must choose one of amount_choices
    amount_choices: list[int] | None
    currency: str
    direction: str
    category: str | None
    category_choices: list[str]
    occurred_on: str  # "2026-12-16"
    occurred_time: str | None  # "19:30"; None on drafts from before migration 0028
    is_changed: bool  # the person changed it since Yosan read it
    # Set on a message's draft: True when "25rb" was read as rupiah for a yen-home person.
    confirm_currency: NotRequired[bool]
    # Set only when True, on a named wait whose amount came with a photo (D112's has_photo).
    photo_was_waiting: NotRequired[bool]


# Why a draft can't be changed or saved, as the caller is told it.
type DraftProblem = Literal[
    "draft_not_found",
    "choose_amount",
    "choose_loan",  # it fits several loans, and none is picked yet (D162)
    "unknown_loan",  # a loan the draft never offered
    "amount_out_of_range",
    "unknown_category",
]


class DraftChangeError(Exception):
    """A change that can't be made; `status` is what the caller is told."""

    def __init__(self, status: DraftProblem) -> None:
        super().__init__(status)
        self.status: DraftProblem = status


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


# A draft as plain JSON. A TypedDict's values don't type-check as JsonValue (its lists are
# list[int], not list[JsonValue]), so `shown_draft` copies it through this adapter, which
# keeps every value as it is.
_DRAFT_AS_JSON = TypeAdapter(dict[str, JsonValue])


def shown_draft(row: RowMapping, category_choices: Sequence[str]) -> dict[str, JsonValue]:
    """`draft_view` of a `select(entry_drafts)` row, as plain JSON: what the admin's
    activity details (activity/details.py) still take until their own types land (A2)."""
    return _DRAFT_AS_JSON.validate_python(draft_view(DraftRow.of(row), category_choices))


def draft_view(draft: DraftRow, category_choices: Sequence[str]) -> ShownDraft:
    """A draft as the front end shows it, for the ✅ / ✏️ buttons, changes included, with the
    categories it may move to (the built-ins and the owner's own, `present_draft`)."""
    current = with_changes(draft)
    clock = current.occurred_time
    return {
        "status": "draft" if current.amount_minor is not None else "choose_amount",
        "draft_id": str(current.draft_id),
        "transaction_name": current.transaction_name,
        "amount_minor": current.amount_minor,
        "amount_choices": current.amount_choices,
        "currency": current.currency,
        "direction": str(current.direction),
        "category": current.category,
        # What the person may change the category to, so the bot and the web offer the same list.
        "category_choices": list(category_choices),
        "occurred_on": current.occurred_on.isoformat(),
        "occurred_time": clock.strftime("%H:%M") if clock else None,
        "is_changed": bool(current.changes),
    }


async def draft_as_shown(connection: AsyncConnection, owner: Owner, draft: DraftRow) -> ShownDraft:
    """The draft as shown, offering the owner's own categories beside the built-ins (D60) and
    the loan it pays (D162)."""
    current = with_changes(draft)
    direction = EntryDirection(current.direction)
    shown = draft_view(draft, await choices_for(connection, owner, direction))
    payment = Payment(
        current.transaction_name,
        current.amount_minor,
        current.currency,
        direction,
        current.occurred_on,
        draft.loan_choice,
    )
    return {**shown, **await loan_on_draft(connection, owner, payment)}


def check_change(draft: DraftRow, change: DraftChange, choices: Sequence[str]) -> None:
    """Refuses what saving would refuse, so a draft never shows what ✅ can't keep. A
    name's length, blanks and card numbers are the request's to refuse (EntryName)."""
    most = MAX_ENTRY_BY_CURRENCY[Currency(draft.currency)]
    for amount in (change.amount_minor, change.loan_amount_minor):
        if amount is not None and not 0 < amount <= most:
            raise DraftChangeError("amount_out_of_range")
    if change.category is not None and change.category not in choices:
        raise DraftChangeError("unknown_category")


async def _refiled(
    connection: AsyncConnection, admission: Admission, draft: DraftRow, change: DraftChange
) -> DraftChange:
    """A flipped direction takes a category of its own side, unless the change names one:
    the owner's taught words, own categories, else the word lists (no model: the person is
    waiting)."""
    current = with_changes(draft)
    if change.direction is None or change.direction == current.direction:
        return change
    if change.category is not None:
        return change
    name = change.transaction_name or current.transaction_name
    entry = CategoryEntry(owner_of(admission), name, change.direction)
    category = await category_without_model(connection, entry) or DEFAULT_SPENDING_CATEGORY
    return replace(change, category=category)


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


def _without_stale_loan(before: DraftRow, after: DraftRow, change: DraftChange) -> DraftRow:
    """The changed draft without what was chosen for a loan it no longer pays."""
    if change.transaction_name is not None and change.loan_id is None:
        after = _without(after, "loan_id")  # picked for the name before
    is_same_loan = after.loan_choice.loan_id == before.loan_choice.loan_id
    if not is_same_loan and change.loan_amount_minor is None:
        after = _without(after, "loan_amount_minor")
    return after


def _without(draft: DraftRow, field: Literal["loan_id", "loan_amount_minor"]) -> DraftRow:
    """The draft with one of the person's changes taken back."""
    changes: StoredChanges = {**(draft.changes or {})}
    changes.pop(field, None)
    return replace(draft, changes=changes)


async def locked_draft(
    connection: AsyncConnection, admission: Admission, draft_id: uuid.UUID
) -> DraftRow:
    """The person's draft, held until the transaction ends; refused when it's gone or not theirs."""
    # Like discarding: the route checks the gates but scopes no rows, so this scopes them.
    await scope_to(connection, owner_of(admission), admission.user_id)
    row = (
        (
            await connection.execute(
                select(entry_drafts)
                .where(
                    entry_drafts.c.draft_id == draft_id, *owns_draft(admission), named_condition()
                )
                .with_for_update()
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise DraftChangeError("draft_not_found")
    return DraftRow.of(row)


async def change_draft(
    connection: AsyncConnection, admission: Admission, draft_id: uuid.UUID, change: DraftChange
) -> ShownDraft:
    """Keeps the change on the draft and returns the draft as it now reads."""
    draft = await locked_draft(connection, admission, draft_id)
    change = await _refiled(connection, admission, draft, change)
    owner = owner_of(admission)
    # The category is checked against the side the draft ends on, flipped or not.
    direction = change.direction or EntryDirection(with_changes(draft).direction)
    check_change(draft, change, await choices_for(connection, owner, direction))
    waiting: StoredChanges = draft.changes or {}
    loan_ids = draft.loan_ids
    if change.transaction_name is not None:  # a new name may pay another loan, or none
        loan_ids = await find_loans(connection, owner, change.transaction_name, draft.currency)
    if change.loan_id is not None and str(change.loan_id) not in (loan_ids or []):
        raise DraftChangeError("unknown_loan")
    changed = replace(draft, changes={**waiting, **change.as_json()}, loan_ids=loan_ids)
    changed = _without_stale_loan(draft, changed, change)
    await connection.execute(
        update(entry_drafts)
        .where(entry_drafts.c.draft_id == draft_id)
        .values(changes=changed.changes, loan_ids=loan_ids)
    )
    return await draft_as_shown(connection, owner, changed)
