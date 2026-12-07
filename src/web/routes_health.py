"""GET /api/health: the web back end is up, for the server's uptime probe.

It answers without asking Ava, so a probe tells "the web is down" apart from Ava's own
health (Ava's GET /health, which compose checks). It isn't traced
(ava.telemetry.UNTRACED_PATHS): a probe every minute would crowd out real traces.
"""

from fastapi import APIRouter

router = APIRouter()


@router.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
