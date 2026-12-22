"""Every route of Yosan's API but /health needs the caller's key (G1), including any route
added later: create_app puts `caller_only` on each router it includes. This walks the
app's own OpenAPI schema, so a new route is checked without a test of its own. (A route
hidden from the schema with include_in_schema=False would escape the walk; none is.)"""

import re

import httpx
import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from ava.api.app import create_app
from ava.settings import AvaSettings
from tests.support.ava_client import CALLER_KEY, MASTER_KEY
from tests.support.scripted_model import failing_model, services_with

# The key is refused before anything touches the database, so none is needed.
UNREACHABLE_DATABASE = "postgresql+asyncpg://nobody@127.0.0.1:1/none"
OPEN_PATHS = {"/health"}
PATH_PARAMETER = re.compile(r"\{[^}]+\}")
A_UUID = "00000000-0000-4000-8000-000000000000"

APP = create_app(
    AvaSettings(caller_key=CALLER_KEY, master_key=MASTER_KEY),
    create_async_engine(UNREACHABLE_DATABASE),
    services_with(failing_model()),
)
PROTECTED = sorted(
    (method.upper(), path)
    for path, operations in APP.openapi()["paths"].items()
    if path not in OPEN_PATHS
    for method in operations
)


def test_the_walk_finds_the_api() -> None:
    assert len(PROTECTED) > 30


@pytest.mark.parametrize(("method", "path"), PROTECTED)
async def test_a_route_without_the_caller_key_is_refused(method: str, path: str) -> None:
    url = PATH_PARAMETER.sub(A_UUID, path)
    transport = httpx.ASGITransport(app=APP)
    async with httpx.AsyncClient(transport=transport, base_url="http://ava") as ava:
        response = await ava.request(method, url)
    assert response.status_code == 401, f"{method} {path} answered {response.status_code}"
