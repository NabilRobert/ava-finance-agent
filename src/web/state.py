"""What the web back end's routes share: settings, the Ava client, and the admin notice."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse

from ava_client import AvaClient
from web.settings import WebSettings

# Sends one line to the admin's Telegram, and only to them (D23).
NotifyAdmin = Callable[[str], Awaitable[None]]


@dataclass(frozen=True)
class WebState:
    settings: WebSettings
    ava: AvaClient
    notify_admin: NotifyAdmin


def web_state(request: Request) -> WebState:
    return request.app.state.web


def forwarded(response: httpx.Response) -> JSONResponse:
    """Ava's answer, status and all, for the browser. Ava never echoes the caller key."""
    return JSONResponse(response.json(), status_code=response.status_code)
