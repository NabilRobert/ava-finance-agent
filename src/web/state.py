"""What the web back end's routes share: settings, the Ava client, and Telegram notices."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx
from aiogram.types import InlineKeyboardMarkup
from fastapi import Request, Response
from fastapi.responses import JSONResponse

from ava_client import AvaClient
from web.settings import WebSettings
from web.turnstile import REFUSE_EVERY_CHECK, TurnstileCheck

# Sends one line to the admin's Telegram, and only to them (D23).
# Every admin notice carries the admin's buttons (Block, or Approve and Decline).
NotifyAdmin = Callable[[str, InlineKeyboardMarkup], Awaitable[None]]
# Sends a newly approved person the first setup's first step on Telegram (D43): their
# Telegram id and the language to ask in.
StartSetup = Callable[[int, str | None], Awaitable[None]]


# Sends one person one plain line on Telegram: their Telegram id and the text. Used to
# tell someone the admin fixed their entry (agreement v4 promises it).
TellPerson = Callable[[int, str], Awaitable[None]]


# Sends one person a line with buttons under it on Telegram: the sign-in notice and its
# "Not me" (web/signin_notice.py).
TellWithButtons = Callable[[int, str, InlineKeyboardMarkup], Awaitable[None]]


async def _no_message(_telegram_user_id: int, _text: str) -> None:
    return None


async def _no_buttons_message(
    _telegram_user_id: int, _text: str, _buttons: InlineKeyboardMarkup
) -> None:
    return None


async def _no_setup_message(_telegram_user_id: int, _language: str | None) -> None:
    return None


@dataclass(frozen=True)
class WebState:
    settings: WebSettings
    ava: AvaClient
    notify_admin: NotifyAdmin
    start_setup: StartSetup = _no_setup_message
    tell_person: TellPerson = _no_message
    tell_with_buttons: TellWithButtons = _no_buttons_message
    check_turnstile: TurnstileCheck = REFUSE_EVERY_CHECK


ENDED_HEADER = "X-Session-Ended"  # Ava's mark on a session signed out everywhere


class SessionEndedError(Exception):
    """Ava refused this request's session: it was signed out everywhere, or blocked."""


async def _raise_if_session_ended(response: httpx.Response) -> None:
    if response.headers.get(ENDED_HEADER):
        raise SessionEndedError


def watch_for_ended_sessions(http: httpx.AsyncClient) -> None:
    """A response hook on the client to Ava, so every route, however it calls Ava, stops at
    an ended session instead of reading the 401 as its own answer."""
    hooks = http.event_hooks
    http.event_hooks = {**hooks, "response": [*hooks["response"], _raise_if_session_ended]}


async def session_ended(request: Request, _error: Exception) -> JSONResponse:
    """Signed out everywhere (or blocked): this browser's cookie goes too."""
    request.session.clear()
    return JSONResponse({"detail": "signed out everywhere: sign in again"}, status_code=401)


def web_state(request: Request) -> WebState:
    return request.app.state.web


BAD_GATEWAY = 502
OK = 200
# What the browser is told when Yosan answers with an error the web can't pass on as it is.
YOSAN_FAILED = "Yosan answered with an error: try again in a moment"


def forwarded(response: httpx.Response) -> JSONResponse:
    """Ava's answer, status and all, for the browser. Ava never echoes the caller key."""
    try:
        body = response.json()
    except ValueError:
        # Not JSON: a crash page or a proxy's error. Say so, without passing it on.
        return JSONResponse({"detail": "Ava answered with an error page"}, status_code=BAD_GATEWAY)
    return JSONResponse(body, status_code=response.status_code)


# What the browser needs from Ava's answer to show a file safely: whether it opens in the page
# or downloads, that it isn't kept, and that it can't run anything (src/ava/api/receipts.py).
FILE_HEADERS = (
    "content-disposition",
    "cache-control",
    "x-content-type-options",
    "content-security-policy",
)


def passed_file(response: httpx.Response) -> Response:
    """A file Ava sent (a receipt, a proof) with its safe headers; a refusal as `forwarded`."""
    if response.status_code != OK:
        return forwarded(response)
    headers = {name: response.headers[name] for name in FILE_HEADERS if name in response.headers}
    media_type = response.headers.get("content-type", "application/octet-stream")
    return Response(response.content, media_type=media_type, headers=headers)
