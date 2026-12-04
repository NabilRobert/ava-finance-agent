"""Entries from a message (D20): the rules draft it, the person confirms it.

`draft_entry` reads a message with the rupiah parser copied from the finance
tracker (src/ava/parsing). A sure amount becomes a draft; an ambiguous one
becomes a draft with the amounts to choose from; no amount means it isn't an
entry, and the front end asks it as a question instead. A card or account
number is refused and nothing of the message is stored. No model is called.

`confirm_draft` saves the draft as an entry, with the person's corrections
(✏️); `discard_draft` drops it. Drafting and confirming are recorded
requests, so the pipeline sees how many drafts are confirmed or corrected.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.tables import entry_drafts, ledger_entries
from ava.gates import Admission, RefusedError, admit, remember_result
from ava.metadata.vocabulary import EntryDirection, RequestKind, RequestStatus, StepKind
from ava.owners import owner_today
from ava.parsing.amount import MAX_ENTRY_RUPIAH, AmbiguityReason
from ava.parsing.message import AmbiguousEntry, Direction, ParsedEntry, parse_message
from ava.parsing.sensitive import looks_sensitive
from ava.recording import Recorder

RUPIAH = "IDR"  # the parser reads rupiah only; other currencies come later (D20)


@dataclass(frozen=True)
class Corrections:
    """What the person changed before saving (✏️); None keeps the draft's value."""

    amount_minor: int | None = None
    transaction_name: str | None = None
    occurred_on: date | None = None

    def any(self) -> bool:
        return any(
            value is not None
            for value in (self.amount_minor, self.transaction_name, self.occurred_on)
        )


@dataclass(frozen=True)
class DraftRequest:
    admission: Admission
    text: str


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


def _draft_row(
    parsed: ParsedEntry | AmbiguousEntry, admission: Admission, today: date
) -> dict[str, Any]:
    return {
        "draft_id": uuid.uuid4(),
        "user_id": admission.user_id,
        "business_id": admission.business_id,
        "transaction_name": parsed.description or parsed.category,
        "amount_minor": parsed.amount_rupiah if isinstance(parsed, ParsedEntry) else None,
        "amount_choices": None
        if isinstance(parsed, ParsedEntry)
        else list(parsed.ambiguity.candidates),
        "currency": RUPIAH,
        "direction": EntryDirection.INCOME
        if parsed.direction == Direction.INCOME
        else EntryDirection.SPENDING,
        "category": parsed.category,
        "occurred_on": today,
    }


def _shown(row: dict[str, Any]) -> dict[str, Any]:
    """A draft as the front end shows it, for the ✅ / ✏️ buttons."""
    return {
        "status": "draft" if row["amount_minor"] is not None else "choose_amount",
        "draft_id": str(row["draft_id"]),
        "transaction_name": row["transaction_name"],
        "amount_minor": row["amount_minor"],
        "amount_choices": row["amount_choices"],
        "currency": row["currency"],
        "direction": str(row["direction"]),
        "category": row["category"],
        "occurred_on": row["occurred_on"].isoformat(),
    }


async def _read_message(
    connection: AsyncConnection, recorder: Recorder, request: DraftRequest
) -> dict[str, Any]:
    with recorder.step(StepKind.PARSE):
        if looks_sensitive(request.text):
            return {"status": "sensitive_number"}  # never stored, not even as a draft
        parsed = parse_message(request.text)
    if parsed is None:
        return {"status": "not_an_entry"}
    if isinstance(parsed, AmbiguousEntry) and not parsed.ambiguity.candidates:
        # Nothing to offer: a question ("...?") goes on as a question, the rest is explained.
        if parsed.ambiguity.reason == AmbiguityReason.NOT_A_TRANSACTION:
            return {"status": "not_an_entry"}
        return {"status": "unreadable", "why": parsed.ambiguity.reason.value}
    today = await owner_today(connection, request.admission.user_id)
    row = _draft_row(parsed, request.admission, today)
    with recorder.step(StepKind.STORE):
        await connection.execute(
            entry_drafts.insert().values(
                **row, request_id=recorder.request_id, created_at=datetime.now(UTC)
            )
        )
    return _shown(row)


async def draft_entry(
    engine: AsyncEngine, request: DraftRequest, caller_key: str
) -> dict[str, Any]:
    admission = request.admission
    recorder = Recorder(admission.user_id, admission.business_id, RequestKind.DRAFT)
    try:
        async with engine.begin() as connection:
            with recorder.step(StepKind.GATE):
                repeat = await admit(connection, admission, caller_key)
            if repeat is not None:
                return repeat
            response = {
                "request_id": str(recorder.request_id),
                **await _read_message(connection, recorder, request),
            }
            assert admission.idempotency_key is not None  # checked by G1
            await remember_result(
                connection, admission.idempotency_key, recorder.request_id, response
            )
            await recorder.save(connection, recorder.request_record(RequestStatus.SUCCEEDED))
        return response
    except RefusedError as refusal:
        return await _refused(engine, recorder, refusal)


async def _refused(
    engine: AsyncEngine, recorder: Recorder, refusal: RefusedError
) -> dict[str, Any]:
    async with engine.begin() as connection:
        await recorder.save(
            connection, recorder.request_record(RequestStatus.REFUSED, refusal.reason)
        )
    return {
        "request_id": str(recorder.request_id),
        "status": "refused",
        "reason": refusal.reason.value,
    }


def _owns_draft(admission: Admission) -> Any:
    business = entry_drafts.c.business_id
    return (
        entry_drafts.c.user_id == admission.user_id,
        business.is_(None) if admission.business_id is None else business == admission.business_id,
    )


def _final_amount(draft: Any, corrections: Corrections) -> int:
    amount = (
        corrections.amount_minor if corrections.amount_minor is not None else draft.amount_minor
    )
    if amount is None:
        raise DraftProblemError("choose_amount")  # still ambiguous: the person must pick one
    if not 0 < amount <= MAX_ENTRY_RUPIAH:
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
    with recorder.step(StepKind.STORE):
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=entry_id,
                user_id=None if admission.business_id else admission.user_id,
                business_id=admission.business_id,
                transaction_name=name,
                amount_minor=amount,
                currency=draft.currency,
                occurred_on=occurred_on,
                direction=draft.direction,
                category=draft.category,
            )
        )
    return {
        "status": "saved",
        "entry_id": str(entry_id),
        "transaction_name": name,
        "amount_minor": amount,
        "currency": draft.currency,
        "occurred_on": occurred_on.isoformat(),
        "direction": str(draft.direction),
        "category": draft.category,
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
        return await _refused(engine, recorder, refusal)
    except DraftProblemError as problem:
        return {"request_id": str(recorder.request_id), "status": problem.status}


async def discard_draft(
    connection: AsyncConnection, admission: Admission, draft_id: uuid.UUID
) -> bool:
    """Drops a draft the person turned down; False if there was none of theirs."""
    result = await connection.execute(
        delete(entry_drafts).where(entry_drafts.c.draft_id == draft_id, *_owns_draft(admission))
    )
    return result.rowcount > 0
