"""The web back end's health routes, for the server's uptime probe. Neither is traced
(ava.telemetry.UNTRACED_PATHS): a probe every minute would crowd out real traces.

GET /api/health   the web back end is up; it doesn't ask Yosan
GET /api/ready    the web back end is up and Yosan answers its own /health (its database
                  too), so a probe here notices Yosan or its database going down
"""

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from web.state import web_state

# Yosan's own health route (src/ava/api_health.py); the web's heartbeat asks it too.
AVA_HEALTH_PATH = "/health"
OK = 200
NOT_READY = 503

router = APIRouter()


@router.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/api/ready")
async def ready(request: Request) -> JSONResponse:
    try:
        answer = await web_state(request).ava.call("GET", AVA_HEALTH_PATH)
    except httpx.TransportError:
        return JSONResponse({"status": "yosan unreachable"}, status_code=NOT_READY)
    if answer.status_code != OK:
        return JSONResponse({"status": "yosan not ready"}, status_code=NOT_READY)
    return JSONResponse({"status": "ok"})
