"""Which channel a call came in by, for the request it starts (migration 0069).

Every client service builds one AvaClient and says what it is on each call, in the
`X-Ava-Channel` header (src/ava_client/__init__.py): the bot telegram, the WhatsApp service
whatsapp, the web back end web. The middleware here keeps it for the length of the call,
and the Recorder reads it when a request starts (request/recording.py), as it reads the
trace id. So no route has to pass it down by hand: there are a dozen routes that start
requests, and a new one gets the channel by itself.

A call without the header, or Ava's own jobs, start requests with no channel: "not known".
A header with any other value is refused, so a misconfigured client shows at once instead
of filling the list with unknowns.
"""

from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from typing import Final

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from ava.metadata.vocabulary import ChatChannel

CHANNEL_HEADER: Final = "X-Ava-Channel"
BAD_REQUEST: Final = 400
# Compose's healthcheck starts no request, so the header means nothing there and is never
# refused: a misconfigured client must not make Ava look down.
UNCHANNELLED_PATHS: Final = frozenset({"/health"})

# None: the call named no channel (or there is no call: one of Ava's own jobs).
_channel: ContextVar[ChatChannel | None] = ContextVar("ava_request_channel", default=None)

Handler = Callable[[Request], Awaitable[Response]]


def current_channel() -> ChatChannel | None:
    """The channel of the call being answered; None outside one, or when it named none."""
    return _channel.get()


def _channel_of(header: str) -> ChatChannel | None:
    """The channel the header names; None when it names none of them."""
    for channel in ChatChannel:
        if header == channel.value:
            return channel
    return None


async def note_channel(request: Request, call_next: Handler) -> Response:
    """Keeps the call's channel for the requests it starts, then forgets it."""
    header = request.headers.get(CHANNEL_HEADER)
    if header is None or request.url.path in UNCHANNELLED_PATHS:
        return await call_next(request)
    channel = _channel_of(header)
    if channel is None:
        named = ", ".join(each.value for each in ChatChannel)
        problem = f"{CHANNEL_HEADER} must be one of {named}"  # never echoes what was sent
        return JSONResponse({"detail": problem}, status_code=BAD_REQUEST)
    # Reset after the call: the tests answer many calls in one task, and a channel kept
    # from one call must not label the next.
    token = _channel.set(channel)
    try:
        return await call_next(request)
    finally:
        _channel.reset(token)
