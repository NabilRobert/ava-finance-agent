"""A draft changed before it's saved: its name, amount, category, day or time (D20).

Changing doesn't save. The change waits in the draft's `changes` column and the draft comes
back as it now reads, with its ✅ again, so every entry is confirmed as it will be kept: a
category tapped on Telegram, an amount typed, a date fixed on the web. The draft's own
columns stay as Yosan read the message, so the grade of the reading (D33) still compares
what was read with what was kept; confirm.py applies the changes when the person saves.
"""

import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, time
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import entry_drafts
from ava.entries.categories import remembered_category, words_of
from ava.entries.custom_categories import choices_for
from ava.gates import Admission
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection
from ava.owner_scope import scope_to
from ava.owners import owner_of
from ava.parsing.amount import Currency
from ava.parsing.home_currency import MAX_ENTRY_BY_CURRENCY
from ava.parsing.message import Direction, read_category


@dataclass(frozen=True)
class DraftChange:
    """What the person changed; None leaves a field as it was."""

    transaction_name: str | None = None
    amount_minor: int | None = None
    category: str | None = None
    occurred_on: date | None = None
    occurred_time: time | None = None
    direction: EntryDirection | None = None  # spending or income, flipped on the card

    def as_json(self) -> dict[str, Any]:
        """The fields given, as the `changes` column keeps them (dates as ISO text)."""
        given = {name: value for name, value in asdict(self).items() if value is not None}
        return {
            name: value.isoformat() if isinstance(value, date | time) else value
            for name, value in given.items()
        }

    @classmethod
    def from_json(cls, stored: dict[str, Any] | None) -> "DraftChange":
        stored = stored or {}
        day, clock = stored.get("occurred_on"), stored.get("occurred_time")
        return cls(
            transaction_name=stored.get("transaction_name"),
            amount_minor=stored.get("amount_minor"),
            category=stored.get("category"),
            occurred_on=date.fromisoformat(day) if day else None,
            occurred_time=time.fromisoformat(clock) if clock else None,
            direction=EntryDirection(stored["direction"]) if stored.get("direction") else None,
        )


class DraftChangeError(Exception):
    """A change that can't be made; `status` is what the caller is told."""

    def __init__(self, status: str) -> None:
        super().__init__(status)
        self.status = status


def _with_changes(row: Any) -> dict[str, Any]:
    """The draft as it reads now: as read, with the person's changes on top."""
    current = dict(row)
    for name, value in asdict(DraftChange.from_json(current.get("changes"))).items():
        if value is not None:
            current[name] = value
    return current


def shown_draft(row: Any, category_choices: Sequence[str]) -> dict[str, Any]:
    """A draft as the front end shows it, for the ✅ / ✏️ buttons, changes included, with the
    categories it may move to (the built-ins and the owner's own, `draft_as_shown`)."""
    current = _with_changes(row)
    clock: time | None = current.get("occurred_time")
    return {
        "status": "draft" if current["amount_minor"] is not None else "choose_amount",
        "draft_id": str(current["draft_id"]),
        "transaction_name": current["transaction_name"],
        "amount_minor": current["amount_minor"],
        "amount_choices": current["amount_choices"],
        "currency": current["currency"],
        "direction": str(current["direction"]),
        "category": current["category"],
        # What the person may change the category to, so the bot and the web offer the same list.
        "category_choices": list(category_choices),
        "occurred_on": current["occurred_on"].isoformat(),
        "occurred_time": clock.strftime("%H:%M") if clock else None,
        "is_changed": bool(current.get("changes")),
    }


async def draft_as_shown(connection: AsyncConnection, owner: Owner, row: Any) -> dict[str, Any]:
    """The draft as shown, offering the owner's own categories beside the built-ins (D60)."""
    direction = EntryDirection(_with_changes(row)["direction"])
    return shown_draft(row, await choices_for(connection, owner, direction))


def check_change(draft: Any, change: DraftChange, choices: Sequence[str]) -> None:
    """Refuses what saving would refuse, so a draft never shows what ✅ can't keep. A
    name's length and blanks are the request's to refuse (EntryName)."""
    amount = change.amount_minor
    most = MAX_ENTRY_BY_CURRENCY[Currency(draft["currency"])]
    if amount is not None and not 0 < amount <= most:
        raise DraftChangeError("amount_out_of_range")
    if change.category is not None and change.category not in choices:
        raise DraftChangeError("unknown_category")


async def _refiled(
    connection: AsyncConnection, admission: Admission, draft: Any, change: DraftChange
) -> DraftChange:
    """A flipped direction takes a category of its own side, unless the change names one:
    the owner's taught words, else the word lists (no model: the person is waiting)."""
    current = _with_changes(draft)
    if change.direction is None or change.direction == current["direction"]:
        return change
    if change.category is not None:
        return change
    words = words_of(change.transaction_name or current["transaction_name"])
    owner = owner_of(admission)
    taught = await remembered_category(connection, owner, words, change.direction)
    category = taught or read_category(words, Direction(change.direction.value))
    return replace(change, category=category)


def owns_draft(admission: Admission) -> Any:
    business = entry_drafts.c.business_id
    return (
        entry_drafts.c.user_id == admission.user_id,
        business.is_(None) if admission.business_id is None else business == admission.business_id,
    )


async def change_draft(
    connection: AsyncConnection, admission: Admission, draft_id: uuid.UUID, change: DraftChange
) -> dict[str, Any]:
    """Keeps the change on the draft and returns the draft as it now reads."""
    # Like discarding: the route checks the gates but scopes no rows, so this scopes them.
    await scope_to(connection, owner_of(admission), admission.user_id)
    draft = (
        (
            await connection.execute(
                select(entry_drafts)
                .where(entry_drafts.c.draft_id == draft_id, *owns_draft(admission))
                .with_for_update()
            )
        )
        .mappings()
        .first()
    )
    if draft is None:
        raise DraftChangeError("draft_not_found")
    change = await _refiled(connection, admission, draft, change)
    owner = owner_of(admission)
    # The category is checked against the side the draft ends on, flipped or not.
    direction = change.direction or EntryDirection(_with_changes(draft)["direction"])
    check_change(draft, change, await choices_for(connection, owner, direction))
    waiting: dict[str, Any] = draft["changes"] or {}
    changes: dict[str, Any] = {**waiting, **change.as_json()}
    await connection.execute(
        update(entry_drafts).where(entry_drafts.c.draft_id == draft_id).values(changes=changes)
    )
    return await draft_as_shown(connection, owner, {**draft, "changes": changes})
