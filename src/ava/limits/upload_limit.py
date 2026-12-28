"""Refuses an upload that says it's too big before its body is read.

Starlette writes a whole multipart body to a temporary file before the route can look at
it, so a 1 GB upload was received in full and only then refused. An upload whose
Content-Length is past the file limit plus room for the form around it is now refused at
once. One sent without a length is still read; the server's Caddy caps every body too
(ops/deploy/Caddyfile.example).
"""

import re
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from ava.entries.files import MAX_FILE_BYTES
from ava.metadata.vocabulary import RefusalReason

MULTIPART_ALLOWANCE_BYTES = 64 * 1024  # the form's other fields and the part boundaries
PAYLOAD_TOO_LARGE = 413

Handler = Callable[[Request], Awaitable[Response]]
Middleware = Callable[[Request, Handler], Awaitable[Response]]


def _is_oversized(content_length: str | None) -> bool:
    if content_length is None or not content_length.isdigit():
        return False
    return int(content_length) > MAX_FILE_BYTES + MULTIPART_ALLOWANCE_BYTES


def refuse_oversized_uploads(upload_path: str) -> Middleware:
    """A middleware for one route that takes a file: its path, as a regular expression."""

    async def middleware(request: Request, call_next: Handler) -> Response:
        is_upload = request.method == "POST" and re.fullmatch(upload_path, request.url.path)
        if is_upload and _is_oversized(request.headers.get("content-length")):
            refusal = {"status": "refused", "reason": RefusalReason.FILE_TOO_LARGE.value}
            return JSONResponse(refusal, status_code=PAYLOAD_TOO_LARGE)
        return await call_next(request)

    return middleware
