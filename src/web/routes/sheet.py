"""The web's Google Sheet card on the Account page (A6a, D62), passed through to Yosan for the
signed-in person.

GET   /api/sheet                  assets on, the sheet agreed, Yosan's address, the connection
GET   /api/sheet/notice?language  the sheet notice to show before switching on
POST  /api/sheet                  switch on (under the notice shown) or off: Putuskan
POST  /api/sheet/code             a new A1 code, the same one Telegram shows
POST  /api/sheet/check            Periksa: the pasted link checked, connected when it passes
POST  /api/sheet/refresh          Perbarui sekarang
PATCH /api/sheet                  Bahasa sheet, or the theme picked on this browser
POST  /api/sheet/retry            Coba lagi on a lost sheet
GET   /api/sheet/entries/notice?language  the Catatan tabs' notice (sheet 2.1)
POST  /api/sheet/entries          the Catatan tabs on (under the notice shown) or off

The browser never names a person: the id comes from the session, and a write needs the
change header (`Change`). Yosan's status and body come back as they are (`forwarded`), so
the card reads the same `problem` names the bot does. A web connect sends the browser's theme;
the sheet's language starts as the person's own.
"""

from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.agreement import Language
from ava.content.sheet_tables import SheetLanguage, SheetTheme
from ava.request.fields import NoticeVersion
from web.routes.entries import WEB_CHANNEL
from web.sessions import Change, Person, SignedIn
from web.state import forwarded, web_state

router = APIRouter()
MAX_LINK_CHARS = 2000  # as Yosan's own check (src/ava/api/sheet.py)


class SheetChoice(BaseModel):
    is_on: bool
    notice_version: NoticeVersion


class SheetLink(BaseModel):
    link: str = Field(max_length=MAX_LINK_CHARS)
    theme: SheetTheme


class SheetSettings(BaseModel):
    language: SheetLanguage | None = None
    theme: SheetTheme | None = None


def _path(person: SignedIn, rest: str = "") -> str:
    return f"/v1/people/{person.user_id}/sheet{rest}"


async def _passed(
    request: Request, method: str, path: str, body: dict[str, object] | None = None
) -> JSONResponse:
    ava = web_state(request).ava
    return forwarded(await ava.call(method, path, body=body))


@router.get("/api/sheet")
async def read_sheet(request: Request, person: Person) -> JSONResponse:
    return await _passed(request, "GET", _path(person))


@router.get("/api/sheet/notice")
async def read_notice(
    request: Request, _person: Person, language: Annotated[Language, Query()] = "id"
) -> JSONResponse:
    ava = web_state(request).ava
    return forwarded(await ava.call("GET", "/v1/sheet/notice", params={"language": language}))


@router.post("/api/sheet")
async def choose(request: Request, person: Change, body: SheetChoice) -> JSONResponse:
    choice: dict[str, object] = {**body.model_dump(mode="json"), "channel": WEB_CHANNEL}
    return await _passed(request, "POST", _path(person, "/choice"), choice)


@router.post("/api/sheet/code")
async def make_code(request: Request, person: Change) -> JSONResponse:
    return await _passed(request, "POST", _path(person, "/code"))


@router.post("/api/sheet/check")
async def check(request: Request, person: Change, body: SheetLink) -> JSONResponse:
    return await _passed(request, "POST", _path(person, "/check"), body.model_dump(mode="json"))


@router.post("/api/sheet/refresh")
async def refresh(request: Request, person: Change) -> JSONResponse:
    return await _passed(request, "POST", _path(person, "/refresh"))


@router.patch("/api/sheet")
async def change_settings(request: Request, person: Change, body: SheetSettings) -> JSONResponse:
    changes = body.model_dump(mode="json", exclude_none=True)
    return await _passed(request, "PATCH", _path(person), changes)


@router.post("/api/sheet/retry")
async def retry(request: Request, person: Change) -> JSONResponse:
    return await _passed(request, "POST", _path(person, "/retry"))


@router.get("/api/sheet/entries/notice")
async def read_entries_notice(
    request: Request, _person: Person, language: Annotated[Language, Query()] = "id"
) -> JSONResponse:
    ava = web_state(request).ava
    params = {"language": language}
    return forwarded(await ava.call("GET", "/v1/sheet/entries-notice", params=params))


@router.post("/api/sheet/entries")
async def choose_entries(request: Request, person: Change, body: SheetChoice) -> JSONResponse:
    choice: dict[str, object] = {**body.model_dump(mode="json"), "channel": WEB_CHANNEL}
    return await _passed(request, "POST", _path(person, "/entries"), choice)
