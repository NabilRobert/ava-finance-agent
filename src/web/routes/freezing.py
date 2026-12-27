"""The admin's Freeze and Unfreeze (D102): pause using a person's data at their request.

POST /api/admin/people/{user_id}/freeze     Freeze, with the admin's reason (admin only)
POST /api/admin/people/{user_id}/unfreeze   Unfreeze (admin only)

Ava does the work (src/ava/api/people_list.py); this side adds the admin's own user id, so
Ava refuses the admin's own account, and tells the person on Telegram once, in their own
language. The admin's reason never reaches them. Someone whose only chat is WhatsApp hears
it from Ava with their next reply (src/ava/people/freeze_notices.py, D117).

Registered before business.py, whose `/api/admin/people/{user_id}/{action}` would
otherwise take these paths and refuse the action it doesn't know.
"""

import uuid
from typing import Literal, TypedDict

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from bot.replies import lines_in
from web.routes.business import admin_headers
from web.sessions import Change, admin_only
from web.state import WebState, forwarded, web_state

router = APIRouter()
MAX_REASON_CHARS = 200  # as Ava's FROZEN_REASON_MAX (content/tables.py), which checks again


class FreezeChoice(BaseModel):
    reason: str = Field(min_length=1, max_length=MAX_REASON_CHARS)


class FrozenJson(TypedDict):
    """Ava's answer (ava.api.people_list.FrozenResponse)."""

    status: Literal["frozen", "unfrozen"]
    telegram_user_id: int | None  # None: no Telegram
    language: str | None  # None: the default language


async def _tell_person(state: WebState, changed: FrozenJson) -> None:
    telegram_user_id = changed["telegram_user_id"]
    if telegram_user_id is None:
        return
    lines = lines_in(changed["language"])
    text = lines.frozen if changed["status"] == "frozen" else lines.unfrozen
    await state.tell_person(int(telegram_user_id), text)


async def _changed(state: WebState, path: str, body: dict[str, object]) -> JSONResponse:
    response = await state.ava.call("POST", path, body=body, extra_headers=admin_headers(state))
    if response.is_success:
        await _tell_person(state, response.json())
    return forwarded(response)


@router.post("/api/admin/people/{user_id}/freeze")
async def freeze(
    request: Request, person: Change, user_id: uuid.UUID, choice: FreezeChoice
) -> JSONResponse:
    admin_only(person)
    body: dict[str, object] = {"actor_user_id": person.user_id, "reason": choice.reason}
    return await _changed(web_state(request), f"/v1/admin/people/{user_id}/freeze", body)


@router.post("/api/admin/people/{user_id}/unfreeze")
async def unfreeze(request: Request, person: Change, user_id: uuid.UUID) -> JSONResponse:
    admin_only(person)
    body: dict[str, object] = {"actor_user_id": person.user_id}
    return await _changed(web_state(request), f"/v1/admin/people/{user_id}/unfreeze", body)
