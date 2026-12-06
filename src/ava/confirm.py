"""Saving or dropping a draft entry (D20): the person's ✅, ✏️ or ✖.

`confirm_draft` saves the draft as an entry, with the person's corrections
(✏️); `discard_draft` drops it. Confirming is a recorded request, so the
pipeline sees how many drafts are confirmed or corrected. Either way the draft's own
request is graded (D33): was it kept as Ava read it, with the category she chose?
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.categories import choices_for, remember_category
from ava.content.tables import entry_drafts, ledger_entries
from ava.drafts import refused
from ava.gates import Admission, RefusedError, admit, remember_result
from ava.graders import Grade, grade_draft
from ava.metadata.tables import requests
from ava.metadata.vocabulary import Grader, RequestKind, RequestStatus, StepKind
from ava.metadata.writer import record_grades
from ava.owner_scope import scope_to
from ava.owners import owner_of, person_zone
from ava.parsing.amount import Currency
from ava.parsing.home_currency import MAX_ENTRY_BY_CURRENCY
from ava.recording import Recorder


@dataclass(frozen=True)
class Corrections:
    """What the person changed before saving (✏️); None keeps the draft's value."""

    amount_minor: int | None = None
    transaction_name: str | None = None
    occurred_on: date | None = None
    category: str | None = None  # remembered for the owner's next entries (D31)

    def any(self) -> bool:
        values = (self.amount_minor, self.transaction_name, self.occurred_on, self.category)
        return any(value is not None for value in values)


@dataclass(frozen=True)
class ConfirmRequest:
    admission: Admission
    draft_id: uuid.UUID
    corrections: Corrections


class DraftProblemError(Exception):
    """A confirm that can't go ahead; `status` is what the caller is told."""

    def __init__(self, status: str) -> None:
        super().__init__(status)
        self.status = status


def _owns_draft(admission: Admission) -> Any:
    business = entry_drafts.c.business_id
    return (
        entry_drafts.c.user_id == admission.user_id,
        business.is_(None) if admission.business_id is None else business == admission.business_id,
    )


async def _final_category(
    connection: AsyncConnection,
    admission: Admission,
    draft: Any,
    request_name: str,
    chosen: str | None,
) -> str | None:
    """The draft's category, or the person's choice, which Ava remembers for next time."""
    if chosen is None or chosen == draft.category:
        return draft.category
    if chosen not in choices_for(draft.direction):
        raise DraftProblemError("unknown_category")
    await remember_category(connection, owner_of(admission), request_name, chosen)
    return chosen


def _final_amount(draft: Any, corrections: Corrections) -> int:
    amount = (
        corrections.amount_minor if corrections.amount_minor is not None else draft.amount_minor
    )
    if amount is None:
        raise DraftProblemError("choose_amount")  # still ambiguous: the person must pick one
    if not 0 < amount <= MAX_ENTRY_BY_CURRENCY[Currency(draft.currency)]:
        raise DraftProblemError("amount_out_of_range")
    return amount


async def _save_entry(
    connection: AsyncConnection, recorder: Recorder, request: ConfirmRequest
) -> dict[str, Any]:
    admission, corrections = request.admission, request.corrections
    # Claiming the draft by deleting it makes a double tap save once: a second confirm
    # waits for this transaction, then finds nothing. Any problem below rolls it back.
    draft = (
        await connection.execute(
            delete(entry_drafts)
            .where(entry_drafts.c.draft_id == request.draft_id, *_owns_draft(admission))
            .returning(*entry_drafts.c)
        )
    ).first()
    if draft is None:
        raise DraftProblemError("draft_not_found")
    if corrections.any():
        with recorder.step(StepKind.CORRECT):
            pass  # recorded so the pipeline can count corrected drafts
    entry_id = uuid.uuid4()
    name: str = corrections.transaction_name or draft.transaction_name
    amount = _final_amount(draft, corrections)
    occurred_on: date = corrections.occurred_on or draft.occurred_on
    category = await _final_category(connection, admission, draft, name, corrections.category)
    with recorder.step(StepKind.STORE):
        stored = await connection.execute(
            ledger_entries.insert()
            .values(
                entry_id=entry_id,
                user_id=None if admission.business_id else admission.user_id,
                business_id=admission.business_id,
                transaction_name=name,
                amount_minor=amount,
                currency=draft.currency,
                occurred_on=occurred_on,
                direction=draft.direction,
                category=category,
            )
            .returning(ledger_entries.c.saved_at)
        )
    saved_at: datetime = stored.scalar_one()  # the column's default, now()
    zone = await person_zone(connection, admission.user_id)
    kept_as_read = (name, amount, occurred_on, category) == (
        draft.transaction_name,
        draft.amount_minor,
        draft.occurred_on,
        draft.category,
    )
    grades = grade_draft(kept_as_read=kept_as_read, kept_category=category == draft.category)
    await _grade_draft_request(connection, draft.request_id, grades)
    return {
        "status": "saved",
        "entry_id": str(entry_id),
        "transaction_name": name,
        "amount_minor": amount,
        "currency": draft.currency,
        "occurred_on": occurred_on.isoformat(),
        "direction": str(draft.direction),
        "category": category,
        # In the person's own time zone, so the bot can show its time as it is.
        "saved_at": saved_at.astimezone(zone).isoformat(timespec="minutes"),
    }


async def confirm_draft(
    engine: AsyncEngine, request: ConfirmRequest, caller_key: str
) -> dict[str, Any]:
    admission = request.admission
    recorder = Recorder(admission.user_id, admission.business_id, RequestKind.CONFIRM)
    try:
        async with engine.begin() as connection:
            with recorder.step(StepKind.GATE):
                repeat = await admit(connection, admission, caller_key)
            if repeat is not None:
                return repeat
            response = {
                "request_id": str(recorder.request_id),
                **await _save_entry(connection, recorder, request),
            }
            assert admission.idempotency_key is not None  # checked by G1
            await remember_result(
                connection, admission.idempotency_key, recorder.request_id, response
            )
            await recorder.save(connection, recorder.request_record(RequestStatus.SUCCEEDED))
        return response
    except RefusedError as refusal:
        return await refused(engine, recorder, refusal)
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
    # The discard route runs no gate (a stranger's discard finds nothing), so it scopes here.
    await scope_to(connection, owner_of(admission), admission.user_id)
    dropped = await connection.execute(
        delete(entry_drafts)
        .where(entry_drafts.c.draft_id == draft_id, *_owns_draft(admission))
        .returning(entry_drafts.c.request_id)
    )
    request_id = dropped.scalar()
    if request_id is None:
        return False
    await _grade_draft_request(connection, request_id, [Grade(Grader.DRAFT_KEPT, False)])
    return True
