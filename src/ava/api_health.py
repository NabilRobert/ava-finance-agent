"""GET /health: whether Ava is up and its database answers.

For compose's healthcheck (ops/deploy/compose.prod.yaml), so the bot and the web back end
start only once Ava can serve them. It needs no caller key, since it says nothing but
whether Ava is ready. It isn't traced (telemetry.UNTRACED_PATHS): compose asks every few
seconds, and the heartbeat spans already say whether Ava is up.
"""

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ava.api_shared import state_of
from ava.telemetry import CHECK_TIMEOUT_SECONDS, database_check

router = APIRouter()


@router.get("/health")
async def health(request: Request) -> JSONResponse:
    try:
        await asyncio.wait_for(database_check(state_of(request).engine)(), CHECK_TIMEOUT_SECONDS)
    except Exception:  # whatever the reason, not ready; the reason isn't the caller's business
        return JSONResponse({"status": "not ready"}, status_code=503)
    return JSONResponse({"status": "ok"})
