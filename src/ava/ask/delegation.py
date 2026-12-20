"""A short-lived token naming whose data an MCP tool call may touch (D11, A9).

Ava mints one per tool call and puts it in the call's `_meta`; mcp-gateway
forwards `_meta` unchanged, and Ava's MCP server verifies it. The model never
sees or sets it, so a prompt can't make a tool read another owner's data.

Plain HMAC rather than Juku's delegation tokens (juku-common): those carry
Juku's own claims (learner, agent chain, tool rules) and would tie Ava to a
paused repo for about 30 lines.
"""

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta

from ava.metadata.records import Owner

TOKEN_VERSION = "v1"  # noqa: S105 -- a format version, not a secret
TOKEN_PARTS = 3  # version.payload.signature
TOKEN_LIFETIME = timedelta(seconds=60)  # one tool call, with room for a slow network
META_KEY = "ava_owner_token"
# The question's language ("en", "id", "ja"), so a tool's words match it (ask/holdings.py).
LANGUAGE_META_KEY = "ava_language"


class TokenError(Exception):
    pass


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _signature(secret: bytes, payload: str) -> str:
    return _encode(hmac.new(secret, f"{TOKEN_VERSION}.{payload}".encode(), hashlib.sha256).digest())


def mint(secret: bytes, owner: Owner, now: datetime | None = None) -> str:
    expires = (now or datetime.now(UTC)) + TOKEN_LIFETIME
    claims = {
        "kind": owner.kind.value,
        "owner": str(owner.owner_id),
        "exp": int(expires.timestamp()),
    }
    payload = _encode(json.dumps(claims, separators=(",", ":")).encode())
    return f"{TOKEN_VERSION}.{payload}.{_signature(secret, payload)}"


def verify(secret: bytes, token: object, now: datetime | None = None) -> Owner:
    """The owner the token names; TokenError if it is missing, forged, altered or expired."""
    if not isinstance(token, str) or len(token.split(".")) != TOKEN_PARTS:
        raise TokenError("missing or malformed owner token")
    version, payload, signature = token.split(".")
    # Bytes, not str: compare_digest raises TypeError on a str with non-ASCII characters.
    expected = _signature(secret, payload).encode()
    if version != TOKEN_VERSION or not hmac.compare_digest(signature.encode(), expected):
        raise TokenError("the owner token's signature doesn't match")
    claims = json.loads(_decode(payload))
    if claims["exp"] < (now or datetime.now(UTC)).timestamp():
        raise TokenError("the owner token has expired")
    return Owner.model_validate({"kind": claims["kind"], "owner_id": claims["owner"]})
