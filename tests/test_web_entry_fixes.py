"""The web's admin fixes someone's entry and the owner is told on Telegram, in one line
saying what changed (src/web/routes_entry_fixes.py, agreement v4)."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from tests.conftest import Databases
from tests.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, web_for

SOMEONE_TELEGRAM_ID = 555000222


@pytest.fixture
async def pair(databases: Databases, tmp_path: Path) -> AsyncGenerator[tuple[Web, Web]]:
    """The admin's console and someone else's browser, both signed in and let in."""
    async with (
        ava_http(databases, tmp_path) as ava,
        web_for(ava) as console,
        web_for(ava) as someone,
    ):
        await console.sign_in(ADMIN_TELEGRAM_ID)
        await someone.sign_in(SOMEONE_TELEGRAM_ID)
        waiting = (await console.browser.get("/api/admin/approvals")).json()
        for person in waiting["users"]:
            await console.browser.post(
                f"/api/admin/approvals/users/{person['user_id']}",
                json={"approve": True},
                headers=console.change_headers(),
            )
        yield console, someone


async def _saved(someone: Web) -> tuple[str, str]:
    drafted = await someone.browser.post(
        "/api/entries/drafts", json={"text": "kopi 25rb"}, headers=someone.change_headers()
    )
    draft = drafted.json()
    saved = await someone.browser.post(
        f"/api/entries/drafts/{draft['draft_id']}/confirm",
        json={},
        headers=someone.change_headers(),
    )
    return draft["request_id"], saved.json()["entry_id"]


async def test_a_fix_reaches_the_owner_on_telegram(pair: tuple[Web, Web]) -> None:
    console, someone = pair
    request_id, entry_id = await _saved(someone)
    fixed = await console.browser.patch(
        f"/api/admin/entries/{entry_id}",
        json={"request_id": request_id, "category": "Hiburan"},
        headers=console.change_headers(),
    )
    assert fixed.status_code == 200, fixed.text
    assert fixed.json()["entry"]["category"] == "Hiburan"
    [(telegram_id, text)] = console.told
    assert telegram_id == SOMEONE_TELEGRAM_ID
    assert "Makan → Hiburan" in text


async def test_only_the_admin_may_fix(pair: tuple[Web, Web]) -> None:
    _, someone = pair
    request_id, entry_id = await _saved(someone)
    refused = await someone.browser.patch(
        f"/api/admin/entries/{entry_id}",
        json={"request_id": request_id, "category": "Hiburan"},
        headers=someone.change_headers(),
    )
    assert refused.status_code == 403
    assert someone.told == []


async def test_a_fix_without_the_sessions_csrf_token_is_refused(pair: tuple[Web, Web]) -> None:
    console, someone = pair
    request_id, entry_id = await _saved(someone)
    refused = await console.browser.patch(
        f"/api/admin/entries/{entry_id}", json={"request_id": request_id, "category": "Hiburan"}
    )
    assert refused.status_code == 403
    assert console.told == []
