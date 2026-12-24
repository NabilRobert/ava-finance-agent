"""Whether Yosan refused because the account is frozen (D102), for every bot path that records
or asks, so each says the one paused line (Lines.frozen) instead of a misleading one.

Yosan's refusal is `{"status": "refused", "reason": "frozen"}` with HTTP 403. Most paths get
it parsed (a draft, a holding, a sheet answer: `is_frozen`); the few that call a route
through `AvaClient.call` get the raw response (`is_frozen_response`).
"""

from collections.abc import Mapping
from typing import Final

import httpx

from ava_client import json_object

FROZEN: Final = "frozen"  # Yosan's RefusalReason for a frozen account
FORBIDDEN: Final = 403  # the status Yosan refuses a frozen account with


def is_frozen(answer: Mapping[str, object]) -> bool:
    """True for Yosan's refusal because the account is frozen."""
    return answer.get("reason") == FROZEN


def is_frozen_response(response: httpx.Response) -> bool:
    """`is_frozen` for an answer not parsed yet; False for anything that isn't a refusal
    in JSON (an error page from a proxy, say)."""
    if response.status_code != FORBIDDEN:
        return False
    try:
        body = json_object(response.json())
    except (ValueError, TypeError):  # not JSON at all, or JSON but not an object
        return False
    return is_frozen(body)
