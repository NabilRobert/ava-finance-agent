"""What the web back end's routes share: settings, the Ava client, and Telegram notices."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse

from ava_client import AvaClient
from web.settings import WebSettings

# Sends one line to the admin's Telegram, and only to them (D23).
NotifyAdmin = Callable[[str], Awaitable[None]]
# Sends a newly approved person the first setup's first step on Telegram (D43): their
# Telegram id and the language to ask in.
StartSetup = Callable[[int, str | None], Awaitable[None]]


# Sends one person one plain line on Telegram: their Telegram id and the text. Used to
# tell someone the admin fixed their entry (agreement v4 promises it).
TellPerson = Callable[[int, str], Awaitable[None]]


async def _no_message(_telegram_user_id: int, _text: str) -> None:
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


def web_state(request: Request) -> WebState:
    return request.app.state.web


BAD_GATEWAY = 502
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
