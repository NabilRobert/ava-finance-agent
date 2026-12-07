"""The daily summary's setting through the web back end (D42): reading it and changing it."""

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


async def test_the_summary_setting_is_read_and_changed(web: Web) -> None:
    await _approved(web)
    before = (await web.browser.get("/api/daily-summary")).json()
    changed = await web.browser.post(
        "/api/daily-summary", json={"at": "21:30"}, headers=web.change_headers()
    )
    assert before == {"is_enabled": True, "at": "00:01"}
    assert changed.json() == {"is_enabled": True, "at": "21:30"}


async def test_changing_the_summary_needs_the_csrf_token(web: Web) -> None:
    await _approved(web)
    response = await web.browser.post("/api/daily-summary", json={"is_enabled": False})
    assert response.status_code == 403


async def test_the_preview_is_the_bots_message_for_today_so_far(web: Web) -> None:
    await _approved(web)
    preview = await web.browser.get("/api/daily-summary/preview")
    text = preview.json()["text"]
    assert text.startswith("Today so far · ")
    assert "Nothing noted." in text
