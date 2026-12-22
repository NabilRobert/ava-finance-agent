"""The admin fixing someone's saved entry from Proses Yosan (D33 addendum, agreement v4).

PATCH /api/admin/entries/{entry_id}   fix it, then tell its owner on Telegram

Yosan checks whose entry it is and whether they're on v4 (src/ava/entries/fixes.py). This
route adds the admin's own id from the session and, once the fix is saved, sends the
owner one line saying what changed (bot/fix_notice.py), unless the owner is the admin.
"""

import uuid
from datetime import time
from typing import TypedDict

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ava.request.fields import BoundedDay
from bot.fix_notice import fix_notice
from bot.replies import lines_in
from web.routes.business import admin_headers
from web.sessions import Change, Person, admin_only
from web.state import WebState, forwarded, web_state

router = APIRouter()


class EntryFix(BaseModel):
    """The story the entry came from, and the fields to fix; Yosan checks each value."""

    request_id: uuid.UUID
    transaction_name: str | None = None
    amount_minor: int | None = None
    category: str | None = None
    occurred_on: BoundedDay | None = None
    occurred_time: time | None = None


class FieldChangeResponse(TypedDict):
    """One fixed field before and after; an amount is a number, a day or time is text."""

    before: str | int | None  # None: the field was empty (no category, no time)
    after: str | int | None


class FixedEntryNaming(TypedDict):
    """What the Telegram line names the fixed entry by."""

    transaction_name: str
    currency: str


class EntryFixedResponse(TypedDict):
    """The fields this route reads from Ava's answer to a fix (the Pydantic model of the same
    name in ava/api/ledger_models.py)."""

    entry: FixedEntryNaming
    changes: dict[str, FieldChangeResponse]  # by field name; empty when nothing changed
    owner_user_id: str
    telegram_user_id: int | None  # None for someone without Telegram
    language: str | None  # None until they pick one


async def _tell_owner(state: WebState, admin: Person, fixed: EntryFixedResponse) -> None:
    """One Telegram line to the owner about the fix; none for no change or the admin."""
    telegram_user_id = fixed.get("telegram_user_id")
    is_admins_own = fixed.get("owner_user_id") == str(admin.user_id)
    if not fixed.get("changes") or telegram_user_id is None or is_admins_own:
        return
    entry = fixed["entry"]
    text = fix_notice(
        lines_in(fixed.get("language")),
        entry["transaction_name"],
        fixed["changes"],
        entry["currency"],
    )
    await state.tell_person(int(telegram_user_id), text)


@router.patch("/api/admin/entries/{entry_id}")
async def fix_entry(
    request: Request, person: Change, entry_id: uuid.UUID, body: EntryFix
) -> JSONResponse:
    admin_only(person)
    state = web_state(request)
    payload = {
        **body.model_dump(mode="json", exclude_none=True),
        "admin_user_id": str(person.user_id),
    }
    response = await state.ava.call(
        "PATCH", f"/v1/admin/entries/{entry_id}", body=payload, extra_headers=admin_headers(state)
    )
    if response.is_success:
        await _tell_owner(state, person, response.json())
    return forwarded(response)
