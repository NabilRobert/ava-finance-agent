"""A bare amount waits for its name (D112): "25rb" is asked "25rb untuk apa?".

A message that is only an amount used to become a draft named and filed "Lainnya", and a
model was paid to file it there. Now drafts.py stores it as a draft with no name yet
(AWAITING_NAME) and the front end asks what it was for. The next message the person
writes comes back to `draft_entry`, on whichever channel, and this module reads it first:

- a cancel word ("batal", "Batal!", read as WhatsApp reads it: parsing/typed_words.py)
  ends the wait, and the waiting draft goes;
- small talk ("halo", "makasih", "ok") or a question starting with a question word
  ("berapa pengeluaran bulan ini") is never a name: it is answered as itself, and the
  amount still waits;
- a name ("kopi") finishes the draft: the name, its side and its category, chosen from the
  name as any message's is, and a day or time it writes ("kopi kemarin"). The usual draft
  comes back;
- anything else ends the wait and is read as itself: an amount ("kopi 35rb") is a new
  entry, a question ("...?") a question.

The wait is kept as a draft row, so it is the person's own data under the same row
security, retention and deletion as any draft, and every channel shares it.
Race-safe: each of a person's messages takes their turn first (an advisory lock), so two
bare amounts at once leave one wait, not two, and of two names at once one names it and
the other, reading after it, is read as itself.
Time-limited: after NAME_WAIT, a waiting draft is never named. The person's next message
drops it, whatever that message is; the retention purge (deletion/retention.py) catches a
wait nobody wrote after.
"""

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Final, Literal, TypedDict

from sqlalchemy import ColumnElement, delete, null, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.router import is_small_talk
from ava.content.tables import entry_drafts
from ava.database.owner_scope import owner_for
from ava.entries.categories import Categorising, choose_category
from ava.entries.categories import Entry as CategoryEntry
from ava.entries.draft_changes import (
    AWAITING_NAME,
    DraftRow,
    ShownDraft,
    draft_as_shown,
    owns_draft,
)
from ava.lists.own_lists import take_turn
from ava.metadata.vocabulary import EntryDirection, StepKind
from ava.parsing.amount import Currency
from ava.parsing.holding_words import QUESTION_WORDS
from ava.parsing.message import Direction, NameReading, name_from, read_name
from ava.parsing.typed_words import is_cancel_word, is_help_word, normal_word
from ava.request.gates import Admission
from ava.request.owners import owner_home_currency, owner_now, owner_of
from ava.request.recording import Recorder

NAME_WAIT = timedelta(minutes=10)  # as long as WhatsApp's open questions stay open
# A question with no question word, asking for a sum: "total belanja minggu ini".
TOTAL_WORDS: Final = ("total", "jumlah", "rekap")
# The advisory lock's name, with the person's id: one turn per person, every scope.
TURN_NAME: Final = "name_wait"


@dataclass(frozen=True)
class NextMessage:
    """The message after a bare amount, as draft_entry has read it."""

    admission: Admission
    text: str
    picked: EntryDirection | None  # the side the person picked (the web's toggle); None: not
    has_amount: bool  # the parser found an amount, or amounts to choose from


class WaitNote(TypedDict):
    """No draft to show: the amount waits for its name, or the wait was cancelled."""

    status: Literal["needs_name", "name_cancelled"]


def _is_waiting() -> ColumnElement[bool]:
    return entry_drafts.c.transaction_name == AWAITING_NAME


async def end_waits(connection: AsyncConnection, admission: Admission) -> None:
    """Drops every draft of the person's still waiting for a name, timed out or not."""
    await connection.execute(delete(entry_drafts).where(_is_waiting(), *owns_draft(admission)))


async def _end_timed_out_waits(connection: AsyncConnection, admission: Admission) -> None:
    """A wait past NAME_WAIT goes at the person's next message, whatever it is, so it never
    lingers as a nameless row until the retention purge."""
    timed_out = entry_drafts.c.created_at <= datetime.now(UTC) - NAME_WAIT
    statement = delete(entry_drafts).where(_is_waiting(), timed_out, *owns_draft(admission))
    await connection.execute(statement)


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
    """Small talk, the help word, or a question that starts with a question word, "?" or
    not: the person is talking to Yosan, not naming the amount. Another question ("kopi?")
    still ends the wait, as read_name refuses it."""
    if is_small_talk(text) or is_help_word(text):
        return True
    words = normal_word(text).split()
    return bool(words) and words[0] in (*QUESTION_WORDS, *TOTAL_WORDS)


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
        return {"status": "name_cancelled"}
    if not message.has_amount and _is_said_as_itself(message.text):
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
    direction = _side_of(reading, naming.message.picked)
    entry = CategoryEntry(owner_of(admission), reading.description, direction)
    category = await choose_category(connection, recorder, entry, categorising)
    occurred_on, occurred_time = await _when_named(connection, admission, waiting, reading)
    # The draft now belongs to this request, the one that made it whole: its grades follow.
    # Its `changes` held only the wait's currency flag, never a change of the person's.
    named = replace(
        waiting,
        request_id=recorder.request_id,
        transaction_name=name_from(reading.description),
        direction=direction,
        category=category,
        occurred_on=occurred_on,
        occurred_time=occurred_time,
        changes=None,
    )
    await _store_name(connection, recorder, named)
    owner = owner_for(admission.user_id, admission.business_id)
    shown = await draft_as_shown(connection, owner, named)
    return {**shown, "confirm_currency": await _confirms_currency(connection, admission, waiting)}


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
                occurred_on=named.occurred_on,
                occurred_time=named.occurred_time,
                changes=null(),  # SQL NULL, as on a draft nobody changed
            )
        )
