"""The web's WhatsApp card on the Account page (D71, W3), passed through to Yosan for the
signed-in person.

GET    /api/whatsapp        whether Yosan has a WhatsApp number, and when this person connected
POST   /api/whatsapp/code   a connect code, Yosan's number and the wa.me link that sends it
DELETE /api/whatsapp        disconnect it

The browser never names a person: the id comes from the session, and a write needs the
change header (`Change`). Yosan's status and body come back as they are (`forwarded`).
The card asks again until the chat's "YA" has connected it.
"""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from web.sessions import Change, Person, SignedIn
from web.state import forwarded, web_state

router = APIRouter()


def _path(person: SignedIn, rest: str = "") -> str:
    return f"/v1/people/{person.user_id}/whatsapp{rest}"


async def _passed(request: Request, method: str, path: str) -> JSONResponse:
    return forwarded(await web_state(request).ava.call(method, path))


@router.get("/api/whatsapp")
async def read_whatsapp(request: Request, person: Person) -> JSONResponse:
    return await _passed(request, "GET", _path(person))


@router.post("/api/whatsapp/code")
async def make_code(request: Request, person: Change) -> JSONResponse:
    return await _passed(request, "POST", _path(person, "/codes"))


@router.delete("/api/whatsapp")
async def disconnect(request: Request, person: Change) -> JSONResponse:
    return await _passed(request, "DELETE", _path(person))
