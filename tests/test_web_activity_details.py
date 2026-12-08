"""The web's Proses Yosan passes the signed-in admin's id on, so the admin's own requests
show in full there (src/web/routes_business.py: activity, D33 2026-12-08)."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from tests.conftest import Databases
from tests.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, web_for


@pytest.fixture
async def admin(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as console:
        await console.sign_in(ADMIN_TELEGRAM_ID)
        yield console


async def test_the_admins_own_message_shows_in_full_on_the_web(admin: Web) -> None:
    waiting = (await admin.browser.get("/api/admin/approvals")).json()
    for person in waiting["users"]:
        await admin.browser.post(
            f"/api/admin/approvals/users/{person['user_id']}",
            json={"approve": True},
            headers=admin.change_headers(),
        )
    drafted = await admin.browser.post(
        "/api/entries/drafts", json={"text": "kopi susu 35rb"}, headers=admin.change_headers()
    )
    assert drafted.status_code == 200, drafted.text
    shown = (await admin.browser.get("/api/admin/activity", params={"hours": 1})).json()
    draft = next(request for request in shown["requests"] if request["kind"] == "draft")
    assert draft["details"]["message"] == "kopi susu 35rb"
