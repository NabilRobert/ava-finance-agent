"""Entries from a message (D20): the rules draft it, the person confirms it.

`draft_entry` reads a message with the parser copied from the finance tracker
(src/ava/parsing), in the owner's home currency (D39): a person's own ledger
reads rupiah and yen, a business ledger rupiah only. A sure amount becomes a
draft; an ambiguous one
becomes a draft with the amounts to choose from; no amount means it isn't an
entry, and the front end asks it as a question instead. A card or account
number is refused and nothing of the message is stored. `draft_from_form`
drafts the web form's entry as typed, with no parsing. A draft's day and time are the
ones the message writes ("tgl 16 dec", "jam 19.30"), else the person's today and now. Either way the
category comes from categories.py: the owner's remembered words, the word
lists, and a model's guess only when those can't place it (D31).

Confirming or discarding a draft is in confirm.py. Drafting is a recorded
request, so the pipeline sees how many drafts are confirmed or corrected.
"""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from functools import partial
from typing import Literal, NotRequired, TypedDict

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.ask.kind_line import kind_line_for
from ava.content.chat_tables import ChatChannel
from ava.content.tables import entry_drafts
from ava.database.owner_scope import owner_for
from ava.entries.categories import Categorising, choose_category
from ava.entries.categories import Entry as CategoryEntry
from ava.entries.draft_changes import ShownDraft, draft_as_shown
from ava.entries.draft_loan import find_loans, find_loans_in
from ava.entries.draft_row import AWAITING_NAME, DraftRow, StoredChanges
from ava.entries.instead_of_entry import asks_instead_of_entry
from ava.entries.name_wait import NextMessage, WaitNote, reply_to_waiting, wait_changes
from ava.entries.question_check import is_plain_question
from ava.metadata.vocabulary import EntryDirection, RequestKind, StepKind
from ava.parsing.amount import AmbiguityReason, Currency, names_an_amount
from ava.parsing.home_currency import apply_home_currency
from ava.parsing.message import (
    AmbiguousEntry,
    Direction,
    ParsedEntry,
    name_from,
    parse_message,
    read_message,
)
from ava.parsing.plan_questions import read_plan_question
from ava.parsing.sensitive import looks_sensitive
from ava.request.gates import Admission
from ava.request.owners import owner_home_currency, owner_now, owner_of
from ava.request.recorded import Gate, recorded_request
from ava.request.recording import Recorder


@dataclass(frozen=True)
class DraftRequest:
    admission: Admission
    text: str
    direction: EntryDirection | None = None  # picked by the person; None: read from the words
    source: ChatChannel | None = None  # where it was written (D63); None: not said
    # The message came with a photo the front end keeps until the amount is named. Only a
    # bare amount's wait reads it (name_wait.wait_changes); any other message ignores it.
    has_photo: bool = False


@dataclass(frozen=True)
class FormDraftRequest:
    """An entry typed into the web form: nothing to read, so nothing to guess."""

    admission: Admission
    transaction_name: str
    amount_minor: int
    direction: EntryDirection
    occurred_on: date
    currency: Currency | None = None  # None: the owner's home currency (D39)
    occurred_time: time | None = None  # None: now, on the person's clock


def _direction_of(parsed: ParsedEntry | AmbiguousEntry) -> EntryDirection:
    return (
        EntryDirection.INCOME if parsed.direction == Direction.INCOME else EntryDirection.SPENDING
    )


def to_the_minute(moment: datetime) -> time:
    return moment.time().replace(second=0, microsecond=0)


def _when(parsed: ParsedEntry | AmbiguousEntry, now: datetime) -> tuple[date, time]:
    """The day and time the message writes, resolved on the person's clock; else now."""
    said_day = parsed.said_date.on(now.date()) if parsed.said_date else None
    said_time = parsed.said_time.at if parsed.said_time else None
    return said_day or now.date(), said_time or to_the_minute(now)


@dataclass(frozen=True)
class Filing:
    """Where the draft goes: spending or income, and its category."""

    direction: EntryDirection
    category: str
    is_category_guessed: bool = False  # the model's guess: kept, it is learned (D123)


class NewDraft(TypedDict):
    """A draft's row as it is inserted into `entry_drafts`, before its request and time."""

    draft_id: uuid.UUID
    user_id: uuid.UUID
    business_id: uuid.UUID | None  # None: the person's own ledger
    transaction_name: str
    amount_minor: int | None  # None while ambiguous: the person picks one of the choices
    amount_choices: list[int] | None  # None once the amount is sure
    currency: Currency
    direction: EntryDirection
    category: str
    is_category_guessed: bool
    occurred_on: date
    occurred_time: time
    source: ChatChannel | None  # where it was written (D63); None: not said
    loan_ids: list[str]  # the loans its name fits (D162)
    changes: NotRequired[StoredChanges]  # a waiting draft's own flags only (name_wait.py)


class DraftNote(TypedDict):
    """A message that became no draft: a card number, not an entry, or unreadable."""

    status: Literal["sensitive_number", "not_an_entry", "unreadable"]
    why: NotRequired[str]  # unreadable only: what made it so (an AmbiguityReason's value)


# Reads a message or a form inside the recorded request's transaction.
type DraftAnswer = ShownDraft | DraftNote | WaitNote
type DraftWork = Callable[[AsyncConnection, Recorder], Awaitable[DraftAnswer]]


def _draft_row(
    parsed: ParsedEntry | AmbiguousEntry,
    admission: Admission,
    now: datetime,
    filing: Filing,
    source: ChatChannel | None,
) -> NewDraft:
    occurred_on, occurred_time = _when(parsed, now)
    return {
        "draft_id": uuid.uuid4(),
        "user_id": admission.user_id,
        "business_id": admission.business_id,
        "transaction_name": name_from(parsed.description) or parsed.category,
        "amount_minor": parsed.amount_minor if isinstance(parsed, ParsedEntry) else None,
        "amount_choices": None
        if isinstance(parsed, ParsedEntry)
        else list(parsed.ambiguity.candidates),
        # Only a business ledger's reading leaves no currency, and it is rupiah (D39).
        "currency": parsed.currency or Currency.IDR,
        "direction": filing.direction,
        "category": filing.category,
        "is_category_guessed": filing.is_category_guessed,
        "occurred_on": occurred_on,
        "occurred_time": occurred_time,
        "source": source,
        "loan_ids": [],
    }


def _read_for_owner(
    admission: Admission, text: str, home: Currency
) -> ParsedEntry | AmbiguousEntry | None:
    """A business ledger stays rupiah, refusing yen (D39); a person's own ledger reads yen."""
    if admission.business_id is not None:
        return parse_message(text)
    result = read_message(text)
    return None if result is None else apply_home_currency(result, home)


async def _entry_unless_question(
    connection: AsyncConnection, request: DraftRequest, home: Currency
) -> tuple[ParsedEntry | AmbiguousEntry | None, bool]:
    """The parser's reading, and True with no reading when the number it found sits in a
    plain question ("3 pengeluaran terbesar bulan ini", bug hunt 158), a plan question
    ("extend my plan 3 months", D147), or a money choice, a task or the tips (D156, fix 6:
    "punya 20jt enaknya diapain"): that is asked. A plan question holds no price, so this
    is never an entry, with plans on or off."""
    parsed = _read_for_owner(request.admission, request.text, home)
    if parsed is None:
        return None, False
    if read_plan_question(request.text) is not None or asks_instead_of_entry(request.text):
        return None, True
    if await is_plain_question(connection, request.admission, request.text):
        return None, True
    return parsed, False


async def _read_message(
    connection: AsyncConnection,
    recorder: Recorder,
    request: DraftRequest,
    categorising: Categorising,
) -> DraftAnswer:
    with recorder.step(StepKind.PARSE):
        if looks_sensitive(request.text):
            return {"status": "sensitive_number"}  # never stored, not even as a draft
        home = await owner_home_currency(connection, request.admission)
        parsed, is_question = await _entry_unless_question(connection, request, home)
    has_amount = parsed is not None
    next_message = NextMessage(
        request.admission, request.text, request.direction, has_amount, is_question
    )
    replied = await reply_to_waiting(connection, recorder, next_message, categorising)
    if replied is not None:
        return replied
    if parsed is None:
        return {"status": "not_an_entry"}
    note = _note_instead(request.text, parsed)
    if note is not None:
        return note
    await _count_entry(request.admission, categorising)
    now = await owner_now(connection, request.admission.user_id)
    if isinstance(parsed, ParsedEntry) and not parsed.description:
        return await _wait_for_name(connection, recorder, request, parsed, now)
    direction = request.direction or _direction_of(parsed)
    filing = Filing(direction, parsed.category)  # no words ("3 2"): no model to file by (D112)
    if parsed.description:
        entry = CategoryEntry(owner_of(request.admission), parsed.description, direction)
        chosen = await choose_category(connection, recorder, entry, categorising)
        filing = Filing(direction, chosen.category, chosen.is_guess)
    row = _draft_row(parsed, request.admission, now, filing, request.source)
    row["loan_ids"] = await find_loans_in(
        connection,
        owner_of(request.admission),
        request.text,
        row["transaction_name"],
        row["currency"],
    )
    shown = await _store(connection, recorder, row)
    # "makan 25rb" from a person whose home is yen: the draft asks them to confirm rupiah (D39).
    needs_confirming = parsed.is_currency_implied and parsed.currency is not home
    return {**shown, "confirm_currency": needs_confirming}


def _note_instead(text: str, parsed: ParsedEntry | AmbiguousEntry) -> DraftNote | None:
    """What is said instead of a draft; None when there is one to offer. The kind line's
    message with no real amount ("utang di 5 tempat, aku stres") goes on to Ask, which gives
    the line, never "Rp5 or Rp5.000?" or "write it again with the amount" (D156)."""
    nothing_to_offer = _nothing_to_offer(parsed)
    if kind_line_for(text) and (nothing_to_offer or not names_an_amount(text)):
        return {"status": "not_an_entry"}
    return nothing_to_offer


def _nothing_to_offer(parsed: ParsedEntry | AmbiguousEntry) -> DraftNote | None:
    """An ambiguous amount with no choices: a question ("...?") goes on as a question, the
    rest is explained. None when there is a draft to offer."""
    if isinstance(parsed, ParsedEntry) or parsed.ambiguity.candidates:
        return None
    if parsed.ambiguity.reason == AmbiguityReason.NOT_A_TRANSACTION:
        return {"status": "not_an_entry"}
    return {"status": "unreadable", "why": parsed.ambiguity.reason.value}


async def _count_entry(admission: Admission, categorising: Categorising) -> None:
    """The entry limit (D38) counts drafts made, not messages: a question or a message that
    isn't an entry costs nothing here. A repeat never gets this far (G5)."""
    if categorising.limits is not None:
        await categorising.limits.admit_entry(admission.user_id)


async def _wait_for_name(
    connection: AsyncConnection,
    recorder: Recorder,
    request: DraftRequest,
    parsed: ParsedEntry,
    now: datetime,
) -> WaitNote:
    """D112: a message that is only an amount ("25rb", "35.000 kemarin") is kept with no name
    yet, and the person is asked for one (name_wait.py). Nothing is guessed, so no model is
    paid to file it under Lainnya. `now` is the person's clock, for the draft's day."""
    filing = Filing(request.direction or _direction_of(parsed), parsed.category)
    row = _draft_row(parsed, request.admission, now, filing, request.source)
    row["transaction_name"] = AWAITING_NAME
    row["changes"] = wait_changes(request.admission, parsed.is_currency_implied, request.has_photo)
    await _insert(connection, recorder, row)
    return {"status": "needs_name", "draft_id": str(row["draft_id"])}


async def _insert(connection: AsyncConnection, recorder: Recorder, row: NewDraft) -> None:
    with recorder.step(StepKind.STORE):
        await connection.execute(
            entry_drafts.insert().values(
                **row, request_id=recorder.request_id, created_at=datetime.now(UTC)
            )
        )


async def _store(connection: AsyncConnection, recorder: Recorder, row: NewDraft) -> ShownDraft:
    await _insert(connection, recorder, row)
    draft = DraftRow(
        draft_id=row["draft_id"],
        request_id=recorder.request_id,
        transaction_name=row["transaction_name"],
        amount_minor=row["amount_minor"],
        amount_choices=row["amount_choices"],
        currency=row["currency"],
        direction=row["direction"],
        category=row["category"],
        occurred_on=row["occurred_on"],
        occurred_time=row["occurred_time"],
        source=row["source"],
        loan_ids=row["loan_ids"],
    )
    return await draft_as_shown(connection, owner_for(row["user_id"], row["business_id"]), draft)


async def _store_form(
    connection: AsyncConnection,
    recorder: Recorder,
    request: FormDraftRequest,
    categorising: Categorising,
) -> ShownDraft:
    # The name's card-number check is the request's (EntryName), before anything is counted.
    await _count_entry(request.admission, categorising)
    entry = CategoryEntry(owner_of(request.admission), request.transaction_name, request.direction)
    chosen = await choose_category(connection, recorder, entry, categorising)
    currency = request.currency or await owner_home_currency(connection, request.admission)
    row: NewDraft = {
        "draft_id": uuid.uuid4(),
        "user_id": request.admission.user_id,
        "business_id": request.admission.business_id,
        "transaction_name": request.transaction_name,
        "amount_minor": request.amount_minor,
        "amount_choices": None,
        "currency": currency,
        "direction": request.direction,
        "category": chosen.category,
        "is_category_guessed": chosen.is_guess,
        "occurred_on": request.occurred_on,
        "occurred_time": request.occurred_time
        or to_the_minute(await owner_now(connection, request.admission.user_id)),
        "source": ChatChannel.WEB,  # only the web has the form (D63)
        "loan_ids": await find_loans(
            connection, owner_of(request.admission), request.transaction_name, currency
        ),
    }
    return await _store(connection, recorder, row)


async def draft_entry(
    engine: AsyncEngine,
    request: DraftRequest,
    caller_key: str,
    categorising: Categorising,
    *,
    starts_on: date | None,
) -> dict[str, object]:
    """The draft, or why there is none, or the refusal; as JSON, with its request id."""
    work = partial(_read_message, request=request, categorising=categorising)
    gate = Gate(request.admission, caller_key, starts_on)
    return await _recorded_draft(engine, gate, work)


async def draft_from_form(
    engine: AsyncEngine,
    request: FormDraftRequest,
    caller_key: str,
    categorising: Categorising,
    *,
    starts_on: date | None,
) -> dict[str, object]:
    """The form's draft, or the refusal; as JSON, with its request id."""
    work = partial(_store_form, request=request, categorising=categorising)
    gate = Gate(request.admission, caller_key, starts_on)
    return await _recorded_draft(engine, gate, work)


async def _recorded_draft(engine: AsyncEngine, gate: Gate, read: DraftWork) -> dict[str, object]:
    recorder = Recorder(gate.admission.user_id, gate.admission.business_id, RequestKind.DRAFT)

    async def work(connection: AsyncConnection, recorder: Recorder) -> dict[str, object]:
        # recorded.py still takes a plain dict: it is typed in its own area (A6).
        return {**await read(connection, recorder)}

    return await recorded_request(engine, gate, recorder, work)
