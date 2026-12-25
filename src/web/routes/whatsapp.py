"""The web's WhatsApp card on the Account page (D71, W3), passed through to Yosan for the
signed-in person, and Yosan's chat link for anyone.

GET    /api/whatsapp        whether Yosan has a WhatsApp number, its chat link, and when this
                            person connected
POST   /api/whatsapp/code   a connect code, Yosan's number and the wa.me link that sends it
DELETE /api/whatsapp        disconnect it
GET    /api/whatsapp/chat   public: whether WhatsApp is on and its plain chat link, for the
                            sign-in page's and About's "Chat on WhatsApp"

The browser never names a person: the id comes from the session, and a write needs the
change header (`Change`). Yosan's status and body come back as they are (`forwarded`).
The card asks again until the chat's "YA" has connected it.

The public route is guarded like the public agreement (/api/agreement): it takes no input,
reads only Ava's settings (no database), and answers nothing about any person, so a flood of
it costs one cheap call each. Browsers may keep the answer a few minutes, since the number
changes only with a restart.
"""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from web.sessions import Change, Person, SignedIn
from web.state import forwarded, web_state

router = APIRouter()
OK = 200
# Short enough that switching WhatsApp off reaches a signed-out page within minutes.
CHAT_CACHE = "public, max-age=300"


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


@router.get("/api/whatsapp/chat")
async def read_chat(request: Request) -> JSONResponse:
    answer = await _passed(request, "GET", "/v1/whatsapp/chat")
    if answer.status_code == OK:  # an outage's answer isn't kept
        answer.headers["Cache-Control"] = CHAT_CACHE
    return answer
