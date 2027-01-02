"""A draft changed before it's saved: its name, amount, category, day or time (D20).

Changing doesn't save. The change waits in the draft's `changes` column and the draft comes
back as it now reads, with its ✅ again, so every entry is confirmed as it will be kept: a
category tapped on Telegram, an amount typed, a date fixed on the web. The draft's own
columns stay as Yosan read the message, so the grade of the reading (D33) still compares
what was read with what was kept; confirm.py applies the changes when the person saves.
"""

import uuid
from collections.abc import Sequence
from dataclasses import replace
from typing import Literal, NotRequired

from pydantic import JsonValue, TypeAdapter
from sqlalchemy import RowMapping, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import entry_drafts
from ava.database.owner_scope import scope_to
from ava.entries.categories import Entry as CategoryEntry
from ava.entries.categories import category_without_model
from ava.entries.custom_categories import choices_for
from ava.entries.draft_loan import LoanOnDraft, Payment, find_loans, loan_on_draft
from ava.entries.draft_row import (
    DraftChange,
    DraftRow,
    StoredChanges,
    named_condition,
    owns_draft,
    with_changes,
)
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection
from ava.parsing.amount import Currency
from ava.parsing.home_currency import MAX_ENTRY_BY_CURRENCY
from ava.parsing.keywords import DEFAULT_SPENDING_CATEGORY
from ava.request.gates import Admission
from ava.request.owners import owner_of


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
