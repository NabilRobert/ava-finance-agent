"""Saving or dropping a draft entry (D20): the person's ✅, ✏️ or ✖.

`confirm_draft` saves the draft as an entry, with the changes the person made to it
before (draft_changes.py) and any sent with the ✅; `discard_draft` drops it.
Confirming is a recorded request, so the pipeline sees how many drafts are confirmed or
corrected. Either way the draft's own
request is graded (D33): was it kept as Ava read it, with the category she chose?
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Literal, NamedTuple, TypedDict

from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.ask.graders import Grade, grade_draft
from ava.content.tables import entry_drafts, ledger_entries
from ava.database.owner_scope import scope_to
from ava.entries.custom_categories import choices_for
from ava.entries.draft_changes import (
    DraftChange,
    DraftProblem,
    DraftRow,
    named_condition,
    owns_draft,
)
from ava.entries.taught_words import learn_kept_guess, remember_category
from ava.metadata.tables import requests
from ava.metadata.vocabulary import EntryDirection, Grader, RequestKind, StepKind
from ava.metadata.writer import record_grades
from ava.parsing.amount import Currency
from ava.parsing.home_currency import MAX_ENTRY_BY_CURRENCY
from ava.request.gates import Admission
from ava.request.owners import owner_of, person_zone
from ava.request.recorded import Gate, recorded_request
from ava.request.recording import Recorder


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


@dataclass(frozen=True)
class ConfirmRequest:
    admission: Admission
    draft_id: uuid.UUID
    corrections: Corrections


class DraftProblemError(Exception):
    """A confirm that can't go ahead; `status` is what the caller is told."""

    def __init__(self, status: DraftProblem) -> None:
        super().__init__(status)
        self.status: DraftProblem = status


@dataclass(frozen=True)
class Choosing:
    """What the category is chosen for: the entry's name, the category picked (None keeps
    the draft's) and the direction it's saved in."""

    name: str
    chosen: str | None
    direction: EntryDirection


async def _final_category(
    connection: AsyncConnection, admission: Admission, draft: DraftRow, choosing: Choosing
) -> str | None:
    """The draft's category, or the person's choice, which Ava remembers for next time. A
    model's guess kept as it was is learned too (D123)."""
    chosen = choosing.chosen
    owner = owner_of(admission)
    if chosen is None or chosen == draft.category:
        if draft.is_category_guessed and draft.category is not None:
            await learn_kept_guess(connection, owner, choosing.name, draft.category)
        return draft.category
    if chosen not in await choices_for(connection, owner, choosing.direction):
        raise DraftProblemError("unknown_category")
    await remember_category(connection, owner, choosing.name, chosen)
    return chosen


def _final_amount(draft: DraftRow, corrections: Corrections) -> int:
    amount = (
        corrections.amount_minor if corrections.amount_minor is not None else draft.amount_minor
    )
    if amount is None:
        raise DraftProblemError("choose_amount")  # still ambiguous: the person must pick one
    if not 0 < amount <= MAX_ENTRY_BY_CURRENCY[Currency(draft.currency)]:
        raise DraftProblemError("amount_out_of_range")
    return amount


class SavedEntry(TypedDict):
    """The confirm's answer once the entry is kept."""

    status: Literal["saved"]
    entry_id: str
    transaction_name: str
    amount_minor: int
    currency: str
    occurred_on: str  # "2026-12-16"
    occurred_time: str | None  # "19:30"; None when the draft had no time
    direction: str
    category: str | None
    saved_at: str  # in the person's own time zone, to the minute


class FinalEntry(NamedTuple):
    """The entry as saved: the draft with the person's corrections."""

    transaction_name: str
    amount_minor: int
    occurred_on: date
    category: str | None
    occurred_time: time | None


async def _claim_draft(connection: AsyncConnection, request: ConfirmRequest) -> DraftRow:
    # Claiming the draft by deleting it makes a double tap save once: a second confirm
    # waits for this transaction, then finds nothing. Any problem later rolls it back.
    draft = (
        (
            await connection.execute(
                delete(entry_drafts)
                .where(
                    entry_drafts.c.draft_id == request.draft_id,
                    *owns_draft(request.admission),
                    named_condition(),
                )
                .returning(*entry_drafts.c)
            )
        )
        .mappings()
        .first()
    )
    if draft is None:
        raise DraftProblemError("draft_not_found")
    return DraftRow.of(draft)


async def _store_entry(
    connection: AsyncConnection,
    admission: Admission,
    draft: DraftRow,
    final: tuple[FinalEntry, EntryDirection],
) -> tuple[uuid.UUID, datetime]:
    """The new entry's id and when it was saved (the column's default, now())."""
    entry_id = uuid.uuid4()
    stored = await connection.execute(
        ledger_entries.insert()
        .values(
            entry_id=entry_id,
            user_id=None if admission.business_id else admission.user_id,
            business_id=admission.business_id,
            currency=draft.currency,
            direction=final[1],
            source=draft.source,  # D63
            **final[0]._asdict(),
        )
        .returning(ledger_entries.c.saved_at)
    )
    return entry_id, stored.scalar_one()


async def _save_entry(
    connection: AsyncConnection, recorder: Recorder, request: ConfirmRequest
) -> SavedEntry:
    admission = request.admission
    draft = await _claim_draft(connection, request)
    corrections = request.corrections.over(DraftChange.from_json(draft.changes))
    if corrections.any():
        with recorder.step(StepKind.CORRECT):
            pass  # recorded so the pipeline can count corrected drafts
    name: str = corrections.transaction_name or draft.transaction_name
    direction = corrections.direction or EntryDirection(draft.direction)
    final = FinalEntry(
        name,
        _final_amount(draft, corrections),
        corrections.occurred_on or draft.occurred_on,
        await _final_category(
            connection, admission, draft, Choosing(name, corrections.category, direction)
        ),
        corrections.occurred_time or draft.occurred_time,
    )
    with recorder.step(StepKind.STORE):
        entry_id, saved_at = await _store_entry(connection, admission, draft, (final, direction))
    zone = await person_zone(connection, admission.user_id)
    as_read = (
        draft.transaction_name,
        draft.amount_minor,
        draft.occurred_on,
        draft.category,
        draft.occurred_time,
    )
    grades = grade_draft(
        kept_as_read=final == as_read, kept_category=final.category == draft.category
    )
    await _grade_draft_request(connection, draft.request_id, grades)
    return {
        "status": "saved",
        "entry_id": str(entry_id),
        "transaction_name": final.transaction_name,
        "amount_minor": final.amount_minor,
        "currency": draft.currency,
        "occurred_on": final.occurred_on.isoformat(),
        "occurred_time": final.occurred_time.strftime("%H:%M") if final.occurred_time else None,
        "direction": str(direction),
        "category": final.category,
        # In the person's own time zone, so the bot can show its time as it is.
        "saved_at": saved_at.astimezone(zone).isoformat(timespec="minutes"),
    }


async def confirm_draft(
    engine: AsyncEngine, request: ConfirmRequest, caller_key: str
) -> dict[str, object]:
    """The saved entry, why it couldn't be saved, or the refusal; as JSON, with its request
    id."""
    admission = request.admission
    recorder = Recorder(admission.user_id, admission.business_id, RequestKind.CONFIRM)

    async def work(connection: AsyncConnection, recorder: Recorder) -> dict[str, object]:
        # recorded.py still takes a plain dict: it is typed in its own area (A6).
        return {**await _save_entry(connection, recorder, request)}

    try:
        return await recorded_request(engine, Gate(admission, caller_key), recorder, work)
    except DraftProblemError as problem:
        return {"request_id": str(recorder.request_id), "status": problem.status}


async def _grade_draft_request(
    connection: AsyncConnection, request_id: uuid.UUID, grades: list[Grade]
) -> None:
    """Grades the request that made the draft, if its row is there (a draft made outside a
    request, as in some tests, has none to grade)."""
    has_request = await connection.scalar(
        select(exists().where(requests.c.request_id == request_id))
    )
    if has_request:
        await record_grades(connection, [grade.record(request_id) for grade in grades])


async def discard_draft(
    connection: AsyncConnection, admission: Admission, draft_id: uuid.UUID
) -> bool:
    """Drops a draft the person turned down; False if there was none of theirs."""
    # The route checks the gates (refusal_of) but scopes no rows, so this scopes them.
    await scope_to(connection, owner_of(admission), admission.user_id)
    dropped = await connection.execute(
        delete(entry_drafts)
        .where(entry_drafts.c.draft_id == draft_id, *owns_draft(admission))
        .returning(entry_drafts.c.request_id)
    )
    request_id = dropped.scalar()
    if request_id is None:
        return False
    await _grade_draft_request(connection, request_id, [Grade(Grader.DRAFT_KEPT, False)])
    return True
