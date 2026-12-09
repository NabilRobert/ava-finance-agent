"""A thumbs up or down from the web (A7): POST /api/questions/{id}/feedback passes the
person's thumb to Yosan, needs the session's CSRF token, and the Ask thread shows it."""

import json
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from tests.conftest import Databases
from tests.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, web_for

PERSON_ID = 4242


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


async def _approved(web: Web) -> None:
    """Signs the person in, then has the admin approve them from a second browser."""
    await web.sign_in(PERSON_ID)
    async with web_for(web.ava) as admin:
        await admin.sign_in(ADMIN_TELEGRAM_ID)
        waiting = (await admin.browser.get("/api/admin/approvals")).json()
        for person in waiting["users"]:
            await admin.browser.post(
                f"/api/admin/approvals/users/{person['user_id']}",
                json={"approve": True},
                headers=admin.change_headers(),
            )


async def _answered(web: Web) -> str:
    """Asks a question; returns the request id Yosan answered it under."""
    response = await web.browser.post(
        "/api/questions", json={"question": "berapa sewa?"}, headers=web.change_headers()
    )
    events = [json.loads(line) for line in response.text.splitlines() if line]
    assert events[-1]["type"] == "done"
    return str(events[-1]["request_id"])


async def test_a_thumb_from_the_web_is_kept_and_shown_in_the_thread(web: Web) -> None:
    await _approved(web)
    request_id = await _answered(web)
    response = await web.browser.post(
        f"/api/questions/{request_id}/feedback",
        json={"rating": "down"},
        headers=web.change_headers(),
    )
    assert response.json() == {"status": "rated", "rating": "down"}
    thread = (await web.browser.get("/api/chat")).json()["messages"]
    assert [message["rating"] for message in thread if message["kind"] == "question"] == ["down"]


async def test_a_thumb_needs_the_sessions_csrf_token(web: Web) -> None:
    await _approved(web)
    request_id = await _answered(web)
    response = await web.browser.post(
        f"/api/questions/{request_id}/feedback", json={"rating": "up"}
    )
    assert response.status_code == 403
