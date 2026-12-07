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
