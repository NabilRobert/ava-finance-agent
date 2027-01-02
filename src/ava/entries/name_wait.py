"""A bare amount waits for its name (D112): "25rb" is asked "25rb untuk apa?".

A message that is only an amount used to become a draft named and filed "Lainnya", and a
model was paid to file it there. Now drafts.py stores it as a draft with no name yet
(AWAITING_NAME) and the front end asks what it was for. The next message the person
writes comes back to `draft_entry`, on whichever channel, and this module reads it first:

- a cancel word ("batal", "Batal!", read as WhatsApp reads it: parsing/typed_words.py)
  ends the wait, and the waiting draft goes;
- a message the router answers with a fixed line ("halo", "siap", "siapa kamu"), one of
  WhatsApp's typed words ("ya", "simpan": parsing/typed_words.py), or a question or report
  that starts with its word ("berapa pengeluaran bulan ini", "apa?", "cek saldo") is never
  a name: it is answered as itself, and the amount still waits;
- a name ("kopi") finishes the draft: the name, its side and its category, chosen from the
  name as any message's is, and a day or time it writes ("kopi kemarin"). The usual draft
  comes back;
- anything else ends the wait and is read as itself: an amount ("kopi 35rb") is a new
  entry, a question ("...?") a question.

The bare amount's answer kept for repeats (its idempotency key) is brought up to date when
the wait ends: a repeat after "kopi" shows the kopi draft, never a stale "untuk apa?".
The wait is kept as a draft row, so it is the person's own data under the same row
security, retention and deletion as any draft, and every channel shares it.
Race-safe: each of a person's messages takes their turn first (an advisory lock), so two
bare amounts at once leave one wait, not two, and of two names at once one names it and
the other, reading after it, is read as itself.
Time-limited: after NAME_WAIT, a waiting draft is never named. The person's next message
drops it, whatever that message is; the retention purge (deletion/retention.py) catches a
wait nobody wrote after.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Final, Literal, TypedDict

from sqlalchemy import ColumnElement, delete, null, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.router import has_fixed_reply
from ava.content.tables import entry_drafts, idempotency_keys
from ava.entries.categories import Categorising, choose_category
from ava.entries.categories import Entry as CategoryEntry
from ava.entries.draft_changes import ShownDraft, draft_as_shown
from ava.entries.draft_loan import find_loans_in
from ava.entries.draft_row import AWAITING_NAME, DraftRow, StoredChanges, owns_draft
from ava.lists.own_lists import take_turn
from ava.metadata.vocabulary import EntryDirection, RequestKind, StepKind
from ava.parsing.amount import Currency
from ava.parsing.message import Direction, NameReading, name_from, read_name
from ava.parsing.typed_words import is_cancel_word, is_never_a_name, opens_a_question
from ava.request.gates import Admission, stored_key
from ava.request.owners import owner_home_currency, owner_now, owner_of
from ava.request.recording import Recorder

NAME_WAIT = timedelta(minutes=10)  # as long as WhatsApp's open questions stay open
# The advisory lock's name, with the person's id: one turn per person, every scope.
TURN_NAME: Final = "name_wait"


@dataclass(frozen=True)
class NextMessage:
    """The message after a bare amount, as draft_entry has read it."""

    admission: Admission
    text: str
    picked: EntryDirection | None  # the side the person picked (the web's toggle); None: not
    has_amount: bool  # the parser found an amount, or amounts to choose from
    is_question: bool = False  # a plain question, its number no amount (bug hunt 158)


class NameAsked(TypedDict):
    """No draft to show yet: the amount waits for its name."""

    status: Literal["needs_name"]
    # The waiting draft's: a front end keys what waits with the amount (a photo) by it.
    draft_id: str


class WaitCancelled(TypedDict):
    status: Literal["name_cancelled"]


type WaitNote = NameAsked | WaitCancelled
CANCELLED: Final[WaitCancelled] = {"status": "name_cancelled"}


def wait_changes(admission: Admission, is_currency_implied: bool, has_photo: bool) -> StoredChanges:
    """A waiting draft's `changes`: whether "25rb" had no currency mark, for D39's question
    once named; where the bare amount's answer is kept, to update when the wait ends; and
    whether a photo waits with it. Only a marker: the photo itself stays in the front end's
    memory, which a restart empties, so the named answer says it waited (_named)."""
    answer_key = stored_key(admission, RequestKind.DRAFT)
    changes: StoredChanges = {"is_currency_implied": is_currency_implied, "answer_key": answer_key}
    if has_photo:
        changes["has_photo"] = True
    return changes


def _is_waiting() -> ColumnElement[bool]:
    return entry_drafts.c.transaction_name == AWAITING_NAME


async def end_waits(connection: AsyncConnection, admission: Admission) -> None:
    """Drops every draft of the person's still waiting for a name, timed out or not."""
    await _drop_waits(connection, *owns_draft(admission))


async def _end_timed_out_waits(connection: AsyncConnection, admission: Admission) -> None:
    """A wait past NAME_WAIT goes at the person's next message, whatever it is, so it never
    lingers as a nameless row until the retention purge."""
    timed_out = entry_drafts.c.created_at <= datetime.now(UTC) - NAME_WAIT
    await _drop_waits(connection, timed_out, *owns_draft(admission))


async def _drop_waits(connection: AsyncConnection, *conditions: ColumnElement[bool]) -> None:
    statement = delete(entry_drafts).where(_is_waiting(), *conditions)
    returned = entry_drafts.c.request_id, entry_drafts.c.changes
    for request_id, changes in await connection.execute(statement.returning(*returned)):
        await _restate_answer(connection, request_id, changes, CANCELLED)


async def _restate_answer(
    connection: AsyncConnection,
    request_id: uuid.UUID,
    changes: StoredChanges | None,
    answer: Mapping[str, object],
) -> None:
    """Replaces a bare amount's kept answer (needs_name) with what became of its wait. A
    repeat of "25rb" (a client retrying after a restart) would otherwise replay needs_name
    after the amount was named or dropped, asking for a name with nothing waiting. Not kept
    at all, the repeat would be read again and wait a second time. `changes` None, or with
    no key: a wait from before keys were kept, left as it is."""
    answer_key = (changes or {}).get("answer_key")
    if answer_key is None:
        return
    kept = {"request_id": str(request_id), **answer}
    statement = update(idempotency_keys).where(idempotency_keys.c.idempotency_key == answer_key)
    await connection.execute(statement.values(response=kept))


async def _waiting_draft(connection: AsyncConnection, admission: Admission) -> DraftRow | None:
    """The person's newest draft still waiting for its name, locked; None if none is. Timed
    out waits are gone already (_end_timed_out_waits)."""
    statement = (
        select(entry_drafts)
        .where(_is_waiting(), *owns_draft(admission))
        .order_by(entry_drafts.c.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    row = (await connection.execute(statement)).mappings().first()
    return None if row is None else DraftRow.of(row)


def _side_of(reading: NameReading, picked: EntryDirection | None) -> EntryDirection:
    """The side the person picked, else the one the name's words say."""
    if picked is not None:
        return picked
    is_income = reading.direction == Direction.INCOME
    return EntryDirection.INCOME if is_income else EntryDirection.SPENDING


def _is_said_as_itself(text: str) -> bool:
    """A fixed line's message, a typed word, or a question or report that starts with its
    word, "?" or not: the person is talking to Yosan, not naming the amount. Another
    question ("kopi?") still ends the wait, as read_name refuses it."""
    return has_fixed_reply(text) or is_never_a_name(text) or opens_a_question(text)


async def reply_to_waiting(
    connection: AsyncConnection,
    recorder: Recorder,
    message: NextMessage,
    categorising: Categorising,
) -> ShownDraft | WaitNote | None:
    """The answer to a waiting bare amount, if this message is about it; None to read the
    message as itself (nothing waits, the message is small talk or a question, or it ended
    the wait)."""
    # One message of a person's at a time, held until the draft's transaction ends: two
    # bare amounts at once would otherwise each find no wait and each leave one. A lock on
    # the person's id, not a row: there may be no waiting row yet to lock, and locking
    # their users row would hold up every other change to it.
    await take_turn(connection, TURN_NAME, message.admission.user_id)
    await _end_timed_out_waits(connection, message.admission)
    waiting = await _waiting_draft(connection, message.admission)
    if waiting is None:
        return None
    if is_cancel_word(message.text):
        await end_waits(connection, message.admission)
        return CANCELLED
    if message.is_question or (not message.has_amount and _is_said_as_itself(message.text)):
        return None  # answered as itself (not_an_entry, then Ask); the amount still waits
    reading = None if message.has_amount else read_name(message.text)
    if reading is None:
        await end_waits(connection, message.admission)
        return None
    return await _named(connection, recorder, waiting, Naming(message, reading), categorising)


@dataclass(frozen=True)
class Naming:
    """The message that names a waiting amount, and how its words were read as a name."""

    message: NextMessage
    reading: NameReading


async def _when_named(
    connection: AsyncConnection, admission: Admission, waiting: DraftRow, reading: NameReading
) -> tuple[date, time | None]:
    """The day and time the name writes ("kopi kemarin"), on the person's clock, as
    drafts.py reads them from a whole message; else the ones the amount was given."""
    occurred_on, occurred_time = waiting.occurred_on, waiting.occurred_time
    if reading.said_date is not None:
        today = (await owner_now(connection, admission.user_id)).date()
        occurred_on = reading.said_date.on(today) or occurred_on  # None: no such day (31 Feb)
    if reading.said_time is not None:
        occurred_time = reading.said_time.at
    return occurred_on, occurred_time


async def _confirms_currency(
    connection: AsyncConnection, admission: Admission, waiting: DraftRow
) -> bool:
    """D39: rupiah read from a "25rb" with no mark is confirmed by a yen-home person, as
    drafts.py asks of a whole message. Whether the mark was missing was kept on the waiting
    draft (drafts.py: _wait_for_name): a typed "Rp 50rb" is not asked."""
    changes = waiting.changes or {}
    if not changes.get("is_currency_implied", False):
        return False
    return Currency(waiting.currency) is not await owner_home_currency(connection, admission)


async def _named(
    connection: AsyncConnection,
    recorder: Recorder,
    waiting: DraftRow,
    naming: Naming,
    categorising: Categorising,
) -> ShownDraft:
    admission, reading = naming.message.admission, naming.reading
    owner, name = owner_of(admission), name_from(reading.description)
    direction = _side_of(reading, naming.message.picked)
    entry = CategoryEntry(owner, reading.description, direction)
    chosen = await choose_category(connection, recorder, entry, categorising)
    occurred_on, occurred_time = await _when_named(connection, admission, waiting, reading)
    # The draft now belongs to this request, the one that made it whole: its grades follow.
    # Its `changes` held only the wait's own flags, never a change of the person's.
    named = replace(
        waiting,
        request_id=recorder.request_id,
        transaction_name=name,
        direction=direction,
        category=chosen.category,
        is_category_guessed=chosen.is_guess,
        occurred_on=occurred_on,
        occurred_time=occurred_time,
        changes=None,
        loan_ids=await find_loans_in(
            connection, owner, naming.message.text, name, waiting.currency
        ),
    )
    await _store_name(connection, recorder, named)
    shown = await draft_as_shown(connection, owner, named)
    answer: ShownDraft = {
        **shown,
        "confirm_currency": await _confirms_currency(connection, admission, waiting),
    }
    if (waiting.changes or {}).get("has_photo", False):
        answer["photo_was_waiting"] = True  # kept in the restated answer too, for a repeat
    await _restate_answer(connection, waiting.request_id, waiting.changes, answer)
    return answer


async def _store_name(connection: AsyncConnection, recorder: Recorder, named: DraftRow) -> None:
    with recorder.step(StepKind.STORE):
        await connection.execute(
            update(entry_drafts)
            .where(entry_drafts.c.draft_id == named.draft_id)
            .values(
                request_id=named.request_id,
                transaction_name=named.transaction_name,
                direction=named.direction,
                category=named.category,
                is_category_guessed=named.is_category_guessed,
                occurred_on=named.occurred_on,
                occurred_time=named.occurred_time,
                loan_ids=named.loan_ids,
                changes=null(),  # SQL NULL, as on a draft nobody changed
            )
        )
