"""Cloudflare Turnstile in front of sending an email code (D74, plan Q18).

The page gets a token from Turnstile's widget; the web back end asks Cloudflare whether it
is good before asking Ava for a code. It fails closed: with no secret key, or when
Cloudflare doesn't say yes, no code is sent. The secret lives in the server's .env
(`TURNSTILE_SECRET_KEY`); local runs use Cloudflare's published test keys, never a real one.
Tests hand the app their own check (`tests/support/web_harness.py`).
"""

from collections.abc import Awaitable, Callable

import httpx
from fastapi import HTTPException

# The widget's token and the visitor's address (Cloudflare uses it as one more signal).
TurnstileCheck = Callable[[str, str | None], Awaitable[bool]]

SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
SITEVERIFY_TIMEOUT_SECONDS = 5.0
UNSET_KEY_MESSAGE = (
    "TURNSTILE_SECRET_KEY is not set: add it to .env (Cloudflare's test secret for local runs) "
    "and start the web again"
)


def cloudflare_check(secret_key: str | None) -> TurnstileCheck:
    async def check(token: str, visitor: str | None) -> bool:
        if not secret_key:
            raise HTTPException(status_code=503, detail=UNSET_KEY_MESSAGE)
        form = {"secret": secret_key, "response": token}
        if visitor:
            form["remoteip"] = visitor
        try:
            async with httpx.AsyncClient(timeout=SITEVERIFY_TIMEOUT_SECONDS) as http:
                answer = await http.post(SITEVERIFY_URL, data=form)
            return answer.is_success and answer.json().get("success") is True
        except (httpx.HTTPError, ValueError):
            return False  # Cloudflare unreachable or garbled: no code, the person retries

    return check


REFUSE_EVERY_CHECK = cloudflare_check(None)  # the default until a key is given
