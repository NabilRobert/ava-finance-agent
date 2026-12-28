"""The bell's routes (D142): Ava's, for the signed-in person.

GET  /api/bell        the newest notices and how many are unread
POST /api/bell/seen   the panel was opened: {up_to}, the newest time it showed

Ava does the work and the checks (src/ava/api/bell.py). It works while plans are off, for
the announcements before the start (D142).
"""

from datetime import datetime
from typing import Final

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel

from web.sessions import Change, Person
from web.state import forwarded, web_state

router = APIRouter()
NO_CONTENT: Final = 204  # Ava's answer to a seen; the browser gets a small JSON instead


class SeenChoice(BaseModel):
    """The newest item's time as the panel showed it; Ava checks it again."""

    up_to: AwareDatetime


def _bell_path(user_id: str, rest: str = "") -> str:
    return f"/v1/people/{user_id}/bell{rest}"


@router.get("/api/bell")
async def my_bell(request: Request, person: Person) -> JSONResponse:
    response = await web_state(request).ava.call("GET", _bell_path(person.user_id))
    return forwarded(response)


@router.post("/api/bell/seen")
async def seen(request: Request, person: Change, choice: SeenChoice) -> JSONResponse:
    up_to: datetime = choice.up_to
    body: dict[str, object] = {"up_to": up_to.isoformat()}
    path = _bell_path(person.user_id, "/seen")
    response = await web_state(request).ava.call("POST", path, body=body)
    if response.status_code == NO_CONTENT:
        return JSONResponse({"status": "seen"})
    return forwarded(response)
