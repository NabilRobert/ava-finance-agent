"""Entries from a message (D20): the rules draft it, the person confirms it.

`draft_entry` reads a message with the parser copied from the finance tracker
(src/ava/parsing), in the owner's home currency (D39): a person's own ledger
reads rupiah and yen, a business ledger rupiah only. A sure amount becomes a
draft; an ambiguous one
becomes a draft with the amounts to choose from; no amount means it isn't an
entry, and the front end asks it as a question instead. A card or account
number is refused and nothing of the message is stored. `draft_from_form`
drafts the web form's entry as typed, with no parsing. Either way the
category comes from categories.py: the owner's remembered words, the word
lists, and a model's guess only when those can't place it (D31).

Confirming or discarding a draft is in confirm.py. Drafting is a recorded
request, so the pipeline sees how many drafts are confirmed or corrected.
"""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import partial
from typing import Any

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.categories import Categorising, choices_for, choose_category
from ava.categories import Entry as CategoryEntry
from ava.content.tables import entry_drafts
from ava.gates import Admission, RefusedError, admit, remember_result
from ava.metadata.vocabulary import EntryDirection, RequestKind, RequestStatus, StepKind
from ava.owners import owner_home_currency, owner_of, owner_today
from ava.parsing.amount import AmbiguityReason, Currency
from ava.parsing.home_currency import apply_home_currency
from ava.parsing.message import (
    AmbiguousEntry,
    Direction,
    ParsedEntry,
    parse_message,
    read_message,
)
from ava.parsing.sensitive import looks_sensitive
from ava.rate_limits import PersonLimits
from ava.recording import Recorder


@dataclass(frozen=True)
class DraftRequest:
    admission: Admission
    text: str


@dataclass(frozen=True)
class FormDraftRequest:
    """An entry typed into the web form: nothing to read, so nothing to guess."""

    admission: Admission
    transaction_name: str
    amount_minor: int
    direction: EntryDirection
    occurred_on: date
    currency: Currency | None = None  # None: the owner's home currency (D39)


# The part of drafting that differs between a message and the form.
DraftWork = Callable[[AsyncConnection, Recorder], Awaitable[dict[str, Any]]]


def _direction_of(parsed: ParsedEntry | AmbiguousEntry) -> EntryDirection:
    return (
        EntryDirection.INCOME if parsed.direction == Direction.INCOME else EntryDirection.SPENDING
    )


def _draft_row(
    parsed: ParsedEntry | AmbiguousEntry, admission: Admission, today: date, category: str
) -> dict[str, Any]:
    return {
        "draft_id": uuid.uuid4(),
        "user_id": admission.user_id,
        "business_id": admission.business_id,
        "transaction_name": parsed.description or parsed.category,
        "amount_minor": parsed.amount_minor if isinstance(parsed, ParsedEntry) else None,
        "amount_choices": None
        if isinstance(parsed, ParsedEntry)
        else list(parsed.ambiguity.candidates),
        # Only a business ledger's reading leaves no currency, and it is rupiah (D39).
        "currency": parsed.currency or Currency.IDR,
        "direction": _direction_of(parsed),
        "category": category,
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
        # What the person may change the category to, so the bot and the web offer the same list.
        "category_choices": list(choices_for(row["direction"])),
        "occurred_on": row["occurred_on"].isoformat(),
    }


def _read_for_owner(
    admission: Admission, text: str, home: Currency
) -> ParsedEntry | AmbiguousEntry | None:
    """A business ledger stays rupiah, refusing yen (D39); a person's own ledger reads yen."""
    if admission.business_id is not None:
        return parse_message(text)
    result = read_message(text)
    return None if result is None else apply_home_currency(result, home)


async def _read_message(
    connection: AsyncConnection,
    recorder: Recorder,
    request: DraftRequest,
    categorising: Categorising,
) -> dict[str, Any]:
    with recorder.step(StepKind.PARSE):
        if looks_sensitive(request.text):
            return {"status": "sensitive_number"}  # never stored, not even as a draft
        home = await owner_home_currency(connection, request.admission)
        parsed = _read_for_owner(request.admission, request.text, home)
    if parsed is None:
        return {"status": "not_an_entry"}
    if isinstance(parsed, AmbiguousEntry) and not parsed.ambiguity.candidates:
        # Nothing to offer: a question ("...?") goes on as a question, the rest is explained.
        if parsed.ambiguity.reason == AmbiguityReason.NOT_A_TRANSACTION:
            return {"status": "not_an_entry"}
        return {"status": "unreadable", "why": parsed.ambiguity.reason.value}
    today = await owner_today(connection, request.admission.user_id)
    name = parsed.description or parsed.category
    entry = CategoryEntry(owner_of(request.admission), name, _direction_of(parsed))
    category = await choose_category(connection, recorder, entry, categorising)
    shown = await _store(
        connection, recorder, _draft_row(parsed, request.admission, today, category)
    )
    # "makan 25rb" from a person whose home is yen: the draft asks them to confirm rupiah (D39).
    needs_confirming = parsed.is_currency_implied and parsed.currency is not home
    return {**shown, "confirm_currency": needs_confirming}


async def _store(
    connection: AsyncConnection, recorder: Recorder, row: dict[str, Any]
) -> dict[str, Any]:
    with recorder.step(StepKind.STORE):
        await connection.execute(
            entry_drafts.insert().values(
                **row, request_id=recorder.request_id, created_at=datetime.now(UTC)
            )
        )
    return _shown(row)


async def _store_form(
    connection: AsyncConnection,
    recorder: Recorder,
    request: FormDraftRequest,
    categorising: Categorising,
) -> dict[str, Any]:
    entry = CategoryEntry(owner_of(request.admission), request.transaction_name, request.direction)
    row = {
        "draft_id": uuid.uuid4(),
        "user_id": request.admission.user_id,
        "business_id": request.admission.business_id,
        "transaction_name": request.transaction_name,
        "amount_minor": request.amount_minor,
        "amount_choices": None,
        "currency": request.currency or await owner_home_currency(connection, request.admission),
        "direction": request.direction,
        "category": await choose_category(connection, recorder, entry, categorising),
        "occurred_on": request.occurred_on,
    }
    return await _store(connection, recorder, row)


async def draft_entry(
    engine: AsyncEngine, request: DraftRequest, caller_key: str, categorising: Categorising
) -> dict[str, Any]:
    work = partial(_read_message, request=request, categorising=categorising)
    return await _recorded_draft(engine, request.admission, caller_key, work, categorising.limits)


async def draft_from_form(
    engine: AsyncEngine, request: FormDraftRequest, caller_key: str, categorising: Categorising
) -> dict[str, Any]:
    work = partial(_store_form, request=request, categorising=categorising)
    return await _recorded_draft(engine, request.admission, caller_key, work, categorising.limits)


async def _recorded_draft(
    engine: AsyncEngine,
    admission: Admission,
    caller_key: str,
    work: DraftWork,
    limits: PersonLimits | None,
) -> dict[str, Any]:
    """The gates (with the person's entry limit), the work, and the request's record, in one
    transaction."""
    recorder = Recorder(admission.user_id, admission.business_id, RequestKind.DRAFT)
    try:
        async with engine.begin() as connection:
            with recorder.step(StepKind.GATE):
                repeat = await admit(connection, admission, caller_key)
                if repeat is None and limits is not None:
                    await limits.admit_entry(admission.user_id)
            if repeat is not None:
                return repeat
            response = {
                "request_id": str(recorder.request_id),
                **await work(connection, recorder),
            }
            assert admission.idempotency_key is not None  # checked by G1
            await remember_result(
                connection, admission.idempotency_key, recorder.request_id, response
            )
            await recorder.save(connection, recorder.request_record(RequestStatus.SUCCEEDED))
        return response
    except RefusedError as refusal:
        return await refused(engine, recorder, refusal)


async def refused(engine: AsyncEngine, recorder: Recorder, refusal: RefusedError) -> dict[str, Any]:
    async with engine.begin() as connection:
        await recorder.save(
            connection, recorder.request_record(RequestStatus.REFUSED, refusal.reason)
        )
    return {
        "request_id": str(recorder.request_id),
        "status": "refused",
        "reason": refusal.reason.value,
    }
