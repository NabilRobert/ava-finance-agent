"""The admin's Pengumuman section on the web (D142): Ava's admin announcement routes, admin
only. The page is web/src/pages/AnnouncementsPage.vue.

GET    /api/admin/announcements                    the newest, drafts and published
POST   /api/admin/announcements                    a new draft, written by this admin
PUT    /api/admin/announcements/{id}               change a draft
DELETE /api/admin/announcements/{id}               delete a draft
GET    /api/admin/announcements/{id}/preview       where it would go, and in which language
POST   /api/admin/announcements/{id}/publish       send it out, as the preview showed it
POST   /api/admin/announcements/{id}/take-down     out of the bell; unsent chats dropped

Ava does the work and the checks (src/ava/api/announcements.py); the bodies are Ava's own
models, so the web takes exactly what Ava takes. The web sends no chat message itself: the
bot sends Telegram's (bot/announcements.py) and WhatsApp's go with the next reply.
"""

import uuid
from collections.abc import Mapping
from typing import Final, Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ava.api.announcements_models import AnnouncementBody, PublishBody
from web.routes.business import admin_headers
from web.sessions import Change, Person, admin_only
from web.state import forwarded, web_state

router = APIRouter()
ADMIN_ANNOUNCEMENTS: Final = "/v1/admin/announcements"
NO_CONTENT: Final = 204  # Ava's answer to a delete; the browser gets a small JSON instead
type Method = Literal["GET", "POST", "PUT", "DELETE"]


async def _to_ava(
    request: Request, method: Method, rest: str = "", body: Mapping[str, object] | None = None
) -> JSONResponse:
    state = web_state(request)
    path = f"{ADMIN_ANNOUNCEMENTS}{rest}"
    response = await state.ava.call(method, path, body=body, extra_headers=admin_headers(state))
    if response.status_code == NO_CONTENT:
        return JSONResponse({"status": "deleted"})
    return forwarded(response)


@router.get("/api/admin/announcements")
async def announcements(request: Request, person: Person) -> JSONResponse:
    admin_only(person)
    return await _to_ava(request, "GET")


@router.post("/api/admin/announcements")
async def new_announcement(
    request: Request, person: Change, written: AnnouncementBody
) -> JSONResponse:
    admin_only(person)
    body = {**written.model_dump(mode="json"), "admin_user_id": person.user_id}
    return await _to_ava(request, "POST", body=body)


@router.put("/api/admin/announcements/{announcement_id}")
async def change_announcement(
    request: Request, person: Change, announcement_id: uuid.UUID, written: AnnouncementBody
) -> JSONResponse:
    admin_only(person)
    body = written.model_dump(mode="json")
    return await _to_ava(request, "PUT", f"/{announcement_id}", body)


@router.delete("/api/admin/announcements/{announcement_id}")
async def remove_announcement(
    request: Request, person: Change, announcement_id: uuid.UUID
) -> JSONResponse:
    admin_only(person)
    return await _to_ava(request, "DELETE", f"/{announcement_id}")


@router.get("/api/admin/announcements/{announcement_id}/preview")
async def preview(request: Request, person: Person, announcement_id: uuid.UUID) -> JSONResponse:
    admin_only(person)
    return await _to_ava(request, "GET", f"/{announcement_id}/preview")


@router.post("/api/admin/announcements/{announcement_id}/publish")
async def publish(
    request: Request, person: Change, announcement_id: uuid.UUID, seen: PublishBody
) -> JSONResponse:
    admin_only(person)
    body = seen.model_dump(mode="json")
    return await _to_ava(request, "POST", f"/{announcement_id}/publish", body)


@router.post("/api/admin/announcements/{announcement_id}/take-down")
async def take_down(request: Request, person: Change, announcement_id: uuid.UUID) -> JSONResponse:
    admin_only(person)
    return await _to_ava(request, "POST", f"/{announcement_id}/take-down")
