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
and holds both server keys (src/web/routes_business.py: activity). The metadata tables
still hold no content: this reads the content tables, request by request.
"""

import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.acceptance import accepted_required_version, agreed_names_shown
from ava.ask.chat import Thread, open_body, person_key, scope_to_thread
from ava.content.agreement_tables import agreement_acceptances
from ava.content.chat_tables import chat_messages
from ava.content.tables import entry_drafts, ledger_entries, users
from ava.entries.custom_categories import built_in_for
from ava.entries.draft_changes import shown_draft
from ava.entries.search import ENTRY_COLUMNS
from ava.metadata.vocabulary import EntryDirection

SHOWN_FROM_VERSION = 3  # the agreement that tells people the admin page shows their text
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


def _what_was_said(body: dict[str, Any]) -> dict[str, Any]:
    """The message, and Yosan's reply: the draft it read, or its answer (cut short)."""
    said: dict[str, Any] = {"message": body.get("text")}
    reply = body.get("reply")
    if isinstance(reply, dict):
        said["read"] = {name: reply[name] for name in READ_FIELDS if name in reply}
    answer = body.get("answer")
    if isinstance(answer, str):
        said["answer"] = answer[:MAX_ANSWER_CHARS]
    return said


async def _from_thread(
    connection: AsyncConnection, key: bytes, thread: Thread, request_ids: list[uuid.UUID]
) -> tuple[dict[uuid.UUID, dict[str, Any]], dict[uuid.UUID, uuid.UUID]]:
    """Each request's exchange, and which saved entry each one became."""
    rows = await connection.execute(
        select(chat_messages).where(
            chat_messages.c.user_id == thread.user_id, chat_messages.c.request_id.in_(request_ids)
        )
    )
    details: dict[uuid.UUID, dict[str, Any]] = {}
    entries: dict[uuid.UUID, uuid.UUID] = {}
    for row in rows.mappings():
        body = open_body(key, row["message_id"], row["sealed_body"]) if row["sealed_body"] else {}
        saved_by = row["confirm_request_id"]
        details[row["request_id"]] = {
            **_what_was_said(body),
            "outcome": str(row["outcome"]) if row["outcome"] else None,
            "channel": str(row["channel"]),
            # The save request of this draft (migration 0029): the story's last step.
            "confirm_request_id": str(saved_by) if saved_by else None,
        }
        if row["entry_id"] is not None:
            entries[row["request_id"]] = row["entry_id"]
    return details, entries


async def _saved_entries(
    connection: AsyncConnection, entry_ids: list[uuid.UUID]
) -> dict[uuid.UUID, dict[str, Any]]:
    rows = await connection.execute(
        select(*ENTRY_COLUMNS).where(ledger_entries.c.entry_id.in_(entry_ids))
    )
    return {row["entry_id"]: dict(row) for row in rows.mappings()}


async def _waiting_drafts(
    connection: AsyncConnection, request_ids: list[uuid.UUID]
) -> dict[uuid.UUID, dict[str, Any]]:
    rows = await connection.execute(
        select(entry_drafts).where(entry_drafts.c.request_id.in_(request_ids))
    )
    # Read across owners for the operator: their own categories stay theirs (row-level
    # security), so the choices shown here are the built-ins.
    return {
        row["request_id"]: shown_draft(row, built_in_for(EntryDirection(row["direction"])))
        for row in rows.mappings()
    }


async def _thread_details(
    connection: AsyncConnection, master_key: bytes, thread: Thread, request_ids: list[uuid.UUID]
) -> dict[uuid.UUID, dict[str, Any]]:
    await scope_to_thread(connection, thread)  # row-level security (D38): this thread only
    key = await person_key(connection, master_key, thread.user_id)
    details, entry_of = await _from_thread(connection, key, thread, request_ids)
    saved = await _saved_entries(connection, list(entry_of.values()))
    drafts = await _waiting_drafts(connection, request_ids)
    for request_id in request_ids:
        found = details.setdefault(request_id, {})
        if request_id in entry_of and entry_of[request_id] in saved:
            found["entry"] = saved[entry_of[request_id]]
        if request_id in drafts:
            found["draft"] = drafts[request_id]
    return {request_id: found for request_id, found in details.items() if found}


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
) -> dict[uuid.UUID, dict[str, Any]]:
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
    people: dict[uuid.UUID, dict[str, Any]] = {}
    for row in rows:
        is_named = row.user_id == admin_id or bool(row.names_agreed)
        people[row.user_id] = {
            "user_id": str(row.user_id),
            "display_name": row.display_name if is_named else None,
            "username": row.username if is_named else None,
            "can_fix": bool(row.can_fix),
        }
    return people


async def shown_details(
    connection: AsyncConnection, master_key: bytes, shown: set[uuid.UUID], rows: list[Any]
) -> dict[uuid.UUID, dict[str, Any]]:
    """The details of the requests in `rows` made by people in `shown`, by request id."""
    by_thread: dict[Thread, list[uuid.UUID]] = defaultdict(list)
    for row in rows:
        if row["user_id"] in shown:
            by_thread[Thread(row["user_id"], row["business_id"])].append(row["request_id"])
    details: dict[uuid.UUID, dict[str, Any]] = {}
    for thread, request_ids in by_thread.items():
        details.update(await _thread_details(connection, master_key, thread, request_ids))
    return details
