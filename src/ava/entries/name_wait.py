"""A bare amount waits for its name (D112): "25rb" is asked "25rb untuk apa?".

A message that is only an amount used to become a draft named and filed "Lainnya", and a
model was paid to file it there. Now drafts.py stores it as a draft with no name yet
(AWAITING_NAME) and the front end asks what it was for. The next message the person
writes comes back to `draft_entry`, on whichever channel, and this module reads it first:

- a cancel word ("batal") ends the wait, and the waiting draft goes;
- a name ("kopi") finishes the draft: the name, its side and its category, chosen from the
  name as any message's is. The usual draft comes back;
- anything else ends the wait and is read as itself: an amount ("kopi 35rb") is a new
  entry, a question ("...?") a question.

The wait is kept as a draft row, so it is the person's own data under the same row
security, retention and deletion as any draft, and every channel shares it.
Race-safe: the waiting row is read FOR UPDATE inside the draft's transaction. Of two
messages at once, one names it; the other waits, then finds it named (Postgres checks the
WHERE again on the newer row) and is read as itself.
Time-limited: after NAME_WAIT, a waiting draft is never named, and the retention purge
removes it with the other drafts (deletion/retention.py).
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Literal, TypedDict

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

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
from ava.metadata.vocabulary import EntryDirection, StepKind
from ava.parsing.amount import Currency
from ava.parsing.message import Direction, NameReading, name_from, read_name
from ava.request.gates import Admission
from ava.request.owners import owner_home_currency, owner_of
from ava.request.recording import Recorder

NAME_WAIT = timedelta(minutes=10)  # as long as WhatsApp's open questions stay open
# The cancel words of the WhatsApp service (whatsapp/words.py), which Ava can't import.
CANCEL_WORDS = frozenset({"batal", "cancel", "取消", "キャンセル"})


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


async def end_waits(connection: AsyncConnection, admission: Admission) -> None:
    """Drops every draft of the person's still waiting for a name, timed out or not."""
    waiting = entry_drafts.c.transaction_name == AWAITING_NAME
    await connection.execute(delete(entry_drafts).where(waiting, *owns_draft(admission)))


async def _waiting_draft(connection: AsyncConnection, admission: Admission) -> DraftRow | None:
    """The person's newest draft still waiting for its name, locked; None if none is."""
    statement = (
        select(entry_drafts)
        .where(
            entry_drafts.c.transaction_name == AWAITING_NAME,
            entry_drafts.c.created_at > datetime.now(UTC) - NAME_WAIT,
            *owns_draft(admission),
        )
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


async def reply_to_waiting(
    connection: AsyncConnection,
    recorder: Recorder,
    message: NextMessage,
    categorising: Categorising,
) -> ShownDraft | WaitNote | None:
    """The answer to a waiting bare amount, if this message is about it; None to read the
    message as itself (nothing waits, or the message ended the wait)."""
    waiting = await _waiting_draft(connection, message.admission)
    if waiting is None:
        return None
    if message.text.strip().casefold() in CANCEL_WORDS:
        await end_waits(connection, message.admission)
        return {"status": "name_cancelled"}
    reading = None if message.has_amount else read_name(message.text)
    if reading is None:
        await end_waits(connection, message.admission)
        return None
    return await _named(connection, recorder, waiting, Naming(message, reading), categorising)


@dataclass(frozen=True)
class Naming:
    message: NextMessage
    reading: NameReading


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
    # The draft now belongs to this request, the one that made it whole: its grades follow.
    named = replace(
        waiting,
        request_id=recorder.request_id,
        transaction_name=name_from(reading.description),
        direction=direction,
        category=category,
    )
    with recorder.step(StepKind.STORE):
        await connection.execute(
            update(entry_drafts)
            .where(entry_drafts.c.draft_id == waiting.draft_id)
            .values(
                request_id=named.request_id,
                transaction_name=named.transaction_name,
                direction=direction,
                category=category,
            )
        )
    owner = owner_for(admission.user_id, admission.business_id)
    shown = await draft_as_shown(connection, owner, named)
    # The amount's currency was read without the name; a yen-home person confirms rupiah.
    home = await owner_home_currency(connection, admission)
    return {**shown, "confirm_currency": Currency(waiting.currency) is not home}
