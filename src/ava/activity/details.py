"""Requests in full on Proses Yosan, for finding and fixing bugs (D33, 2026-12-08).

Agreement v3 tells people the admin page shows their messages, Yosan's replies and the
entries made from them (never photos or files). So a person's requests show in full only
once they have accepted v3, and the admin's own always; everyone else's stay metadata
only, as v2 promised. For each such request Yosan opens what it kept, with that person's
own key:
- the message and Yosan's reply, from the Ask thread (D37): a question and its answer, or
  a message and the draft it was read into (name, amount, day, time, category);
- the draft as it reads now, while it waits for ✅, with the admin's changes;
- the entry as it is now, once saved.
A request outside the thread (the web form, a receipt) has only its draft while it waits.
The admin's user id comes from the web back end, which lets only the admin open the page
and holds both server keys (src/web/routes/business.py: activity). The metadata tables
still hold no content: this reads the content tables, request by request.

`RequestRow` is a listed request's metadata, which activity/overview.py lists and this
module opens; it lives here, the module both of them import.
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from pydantic import JsonValue
from sqlalchemy import ColumnElement, Float, RowMapping, Select, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.acceptance import accepted_required_version, agreed_names_shown
from ava.api.activity_models import (
    DraftDetailsResponse,
    RequestDetails,
    ShownEntryResponse,
    ShownPersonResponse,
    ThreadDetailsResponse,
)
from ava.ask.chat import Thread, open_body, person_key, scope_to_thread
from ava.content.agreement_tables import agreement_acceptances
from ava.content.chat_tables import chat_messages
from ava.content.tables import entry_drafts, ledger_entries, users
from ava.entries.custom_categories import built_in_for
from ava.entries.draft_changes import shown_draft
from ava.entries.draft_row import named_condition
from ava.entries.search import ENTRY_COLUMNS
from ava.metadata.tables import request_channels, requests
from ava.metadata.vocabulary import (
    ChatChannel,
    EntryDirection,
    RefusalReason,
    RequestKind,
    RequestStatus,
)

SHOWN_FROM_VERSION = 3  # the agreement that tells people the admin page shows their text
MILLISECONDS = 1000
MAX_ANSWER_CHARS = 600  # enough to see what went wrong; the thread has the rest
READ_FIELDS = (
    "status",
    "transaction_name",
    "amount_minor",
    "amount_choices",
    "currency",
    "direction",
    "category",
    "occurred_on",
    "occurred_time",
    "why",
)


def latency_ms() -> ColumnElement[float]:
    """How long a request took, from its start to its finish; null while it runs."""
    seconds = func.extract("epoch", requests.c.finished_at - requests.c.started_at)
    return cast(seconds * MILLISECONDS, Float)


@dataclass(frozen=True)
class RequestRow:
    """A row of `requests` as the list reads it, with how long it took."""

    request_id: uuid.UUID
    user_id: uuid.UUID | None  # None once the person was deleted
    business_id: uuid.UUID | None  # None for a personal request
    kind: RequestKind
    status: RequestStatus
    refusal_reason: RefusalReason | None  # None unless it was refused
    cache_hit: bool | None  # None for a request that doesn't look in the answer cache
    trace_id: str | None
    started_at: datetime
    latency_ms: float | None  # None while it hasn't finished
    channel: ChatChannel | None  # None: not known (from before migration 0069, or no caller)


# A statement of RequestRow's columns, in its order, as SQLAlchemy types it.
type RequestSelect = Select[
    uuid.UUID,
    uuid.UUID | None,
    uuid.UUID | None,
    RequestKind,
    RequestStatus,
    RefusalReason | None,
    bool | None,
    str | None,
    datetime,
    float,
    ChatChannel | None,
]


def listed_requests() -> RequestSelect:
    """The columns of a RequestRow, in its order, with each request's channel if known."""
    statement = select(
        requests.c.request_id,
        requests.c.user_id,
        requests.c.business_id,
        requests.c.kind,
        requests.c.status,
        requests.c.refusal_reason,
        requests.c.cache_hit,
        requests.c.trace_id,
        requests.c.started_at,
        latency_ms().label("latency_ms"),
        request_channels.c.channel,
    )
    return statement.select_from(requests.outerjoin(request_channels))


def _exchange_of(body: dict[str, JsonValue], row: RowMapping) -> ThreadDetailsResponse:
    """The message, and Yosan's reply: the draft it read, or its answer (cut short)."""
    text, reply, answer = body.get("text"), body.get("reply"), body.get("answer")
    read = None
    if isinstance(reply, dict):
        read = {name: reply[name] for name in READ_FIELDS if name in reply}
    return ThreadDetailsResponse(
        message=text if isinstance(text, str) else None,
        read=read,
        answer=answer[:MAX_ANSWER_CHARS] if isinstance(answer, str) else None,
        outcome=str(row["outcome"]) if row["outcome"] else None,
        channel=ChatChannel(row["channel"]),
        # The save request of this draft (migration 0029): the story's last step.
        confirm_request_id=row["confirm_request_id"],
    )


async def _from_thread(
    connection: AsyncConnection, key: bytes, thread: Thread, request_ids: list[uuid.UUID]
) -> tuple[dict[uuid.UUID, ThreadDetailsResponse], dict[uuid.UUID, uuid.UUID]]:
    """Each request's exchange, and which saved entry each one became."""
    rows = await connection.execute(
        select(chat_messages).where(
            chat_messages.c.user_id == thread.user_id, chat_messages.c.request_id.in_(request_ids)
        )
    )
    exchanges: dict[uuid.UUID, ThreadDetailsResponse] = {}
    entries: dict[uuid.UUID, uuid.UUID] = {}
    for row in rows.mappings():
        body = open_body(key, row["message_id"], row["sealed_body"]) if row["sealed_body"] else {}
        exchanges[row["request_id"]] = _exchange_of(body, row)
        if row["entry_id"] is not None:
            entries[row["request_id"]] = row["entry_id"]
    return exchanges, entries


async def _saved_entries(
    connection: AsyncConnection, entry_ids: list[uuid.UUID]
) -> dict[uuid.UUID, ShownEntryResponse]:
    rows = await connection.execute(
        select(*ENTRY_COLUMNS).where(ledger_entries.c.entry_id.in_(entry_ids))
    )
    entries = [ShownEntryResponse.model_validate(row, from_attributes=True) for row in rows]
    return {entry.entry_id: entry for entry in entries}


async def _waiting_drafts(
    connection: AsyncConnection, request_ids: list[uuid.UUID]
) -> dict[uuid.UUID, dict[str, JsonValue]]:
    # A bare amount still waiting for its name (D112) is no draft yet: nothing to show.
    rows = await connection.execute(
        select(entry_drafts).where(entry_drafts.c.request_id.in_(request_ids), named_condition())
    )
    # Read across owners for the operator: their own categories stay theirs (row-level
    # security), so the choices shown here are the built-ins.
    return {
        row["request_id"]: shown_draft(row, built_in_for(EntryDirection(row["direction"])))
        for row in rows.mappings()
    }


async def _thread_details(
    connection: AsyncConnection, master_key: bytes, thread: Thread, request_ids: list[uuid.UUID]
) -> dict[uuid.UUID, RequestDetails]:
    await scope_to_thread(connection, thread)  # row-level security (D38): this thread only
    key = await person_key(connection, master_key, thread.user_id)
    exchanges, entry_of = await _from_thread(connection, key, thread, request_ids)
    saved = await _saved_entries(connection, list(entry_of.values()))
    drafts = await _waiting_drafts(connection, request_ids)
    details: dict[uuid.UUID, RequestDetails] = {}
    for request_id in request_ids:
        exchange, draft = exchanges.get(request_id), drafts.get(request_id)
        if exchange is None:  # outside the thread: the draft is all there is, if it waits
            if draft is not None:
                details[request_id] = DraftDetailsResponse(draft=draft)
            continue
        if request_id in entry_of:
            exchange.entry = saved.get(entry_of[request_id])
        exchange.draft = draft
        details[request_id] = exchange
    return details


async def _who_agreed(connection: AsyncConnection, user_ids: set[uuid.UUID]) -> set[uuid.UUID]:
    """The people among `user_ids` who have accepted agreement v3 or later."""
    rows = await connection.execute(
        select(agreement_acceptances.c.user_id).where(
            agreement_acceptances.c.user_id.in_(user_ids),
            agreement_acceptances.c.version >= SHOWN_FROM_VERSION,
        )
    )
    return set(rows.scalars())


async def shown_people(
    connection: AsyncConnection, admin_id: uuid.UUID, user_ids: set[uuid.UUID]
) -> dict[uuid.UUID, ShownPersonResponse]:
    """Who among `user_ids` may show in full (the admin, and people on v3), by user id, and
    whether the admin may fix their entries: the same gate as their own edits, so they
    must be on the newest agreement (v4, which tells them about fixes; entries/fixes.py).

    Telegram names and @usernames come back for the admin and for people on v5, whose
    privacy notice says the operator sees them (D48). Up to v4 it said a name shows only to
    the person, so anyone still on v4 stays their user id and tag here."""
    shown = await _who_agreed(connection, user_ids) | ({admin_id} & user_ids)
    if not shown:
        return {}
    rows = await connection.execute(
        select(
            users.c.user_id,
            users.c.display_name,
            users.c.username,
            # As the gate (gates.py: check_people): a person without Telegram signs nothing.
            or_(
                users.c.telegram_user_id.is_(None), accepted_required_version(users.c.user_id)
            ).label("can_fix"),
            agreed_names_shown(users.c.user_id).label("names_agreed"),
        ).where(users.c.user_id.in_(shown))
    )
    people: dict[uuid.UUID, ShownPersonResponse] = {}
    for row in rows:
        is_named = row.user_id == admin_id or bool(row.names_agreed)
        people[row.user_id] = ShownPersonResponse(
            user_id=row.user_id,
            display_name=row.display_name if is_named else None,
            username=row.username if is_named else None,
            can_fix=bool(row.can_fix),
        )
    return people


async def shown_details(
    connection: AsyncConnection,
    master_key: bytes,
    shown: set[uuid.UUID],
    rows: Sequence[RequestRow],
) -> dict[uuid.UUID, RequestDetails]:
    """The details of the requests in `rows` made by people in `shown`, by request id."""
    by_thread: dict[Thread, list[uuid.UUID]] = defaultdict(list)
    for row in rows:
        if row.user_id is not None and row.user_id in shown:
            by_thread[Thread(row.user_id, row.business_id)].append(row.request_id)
    details: dict[uuid.UUID, RequestDetails] = {}
    for thread, request_ids in by_thread.items():
        details.update(await _thread_details(connection, master_key, thread, request_ids))
    return details
