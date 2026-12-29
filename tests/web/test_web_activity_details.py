"""The web's Proses Yosan passes the signed-in admin's id on, so the admin's own requests
show in full there (src/web/routes/business.py: activity, D33 2026-12-08), on the run
history as on the window (activity_history, D101)."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from web.routes.business import ActivityFilter, HistoryFilter

from ..conftest import Databases
from ..support.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, web_for


@pytest.fixture
async def admin(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as console:
        await console.sign_in(ADMIN_TELEGRAM_ID)
        yield console


async def test_the_admins_own_message_shows_in_full_on_the_web(admin: Web) -> None:
    drafted = await admin.browser.post(
        "/api/entries/drafts", json={"text": "kopi susu 35rb"}, headers=admin.change_headers()
    )
    assert drafted.status_code == 200, drafted.text
    shown = (await admin.browser.get("/api/admin/activity", params={"hours": 1})).json()
    draft = next(request for request in shown["requests"] if request["kind"] == "draft")
    assert draft["details"]["message"] == "kopi susu 35rb"


async def test_the_admins_own_message_shows_in_full_in_the_history(admin: Web) -> None:
    drafted = await admin.browser.post(
        "/api/entries/drafts", json={"text": "teh manis 8rb"}, headers=admin.change_headers()
    )
    assert drafted.status_code == 200, drafted.text
    page = (await admin.browser.get("/api/admin/activity/history", params={"kind": "draft"})).json()
    [draft] = page["requests"]
    assert draft["details"]["message"] == "teh manis 8rb"
    assert page["next_cursor"] is None
    assert "traces_url" in page


async def test_the_history_s_cursor_reaches_ava_as_moments(admin: Web) -> None:
    for text in ("kopi 10rb", "roti 12rb"):
        await admin.browser.post(
            "/api/entries/drafts", json={"text": text}, headers=admin.change_headers()
        )
    history = "/api/admin/activity/history"
    first = (await admin.browser.get(history, params={"kind": "draft", "limit": 1})).json()
    cursor = first["next_cursor"]
    before = {"before_at": cursor["started_at"], "before_id": cursor["request_id"]}
    second = (
        await admin.browser.get(history, params={"kind": "draft", "limit": 1, **before})
    ).json()
    assert first["requests"][0]["details"]["message"] == "roti 12rb"
    assert second["requests"][0]["details"]["message"] == "kopi 10rb"


def test_a_page_the_admin_left_unsized_takes_avas_page_size() -> None:
    """The web sends no limit of its own, so Ava's HISTORY_PAGE alone sizes the page."""
    assert "limit" not in HistoryFilter().model_dump(exclude_none=True)
    assert "limit" not in ActivityFilter().model_dump(exclude_none=True)


async def test_a_request_made_on_the_web_is_tagged_web_and_its_channel_filters(
    admin: Web,
) -> None:
    drafted = await admin.browser.post(
        "/api/entries/drafts", json={"text": "kopi 10rb"}, headers=admin.change_headers()
    )
    assert drafted.status_code == 200, drafted.text
    history = "/api/admin/activity/history"
    web_only = (await admin.browser.get(history, params={"channel": "web"})).json()
    telegram_only = (await admin.browser.get(history, params={"channel": "telegram"})).json()
    assert [request["channel"] for request in web_only["requests"]] == ["web"]
    assert telegram_only["requests"] == []


async def test_the_web_passes_the_ai_filter_on_and_shows_the_share(admin: Web) -> None:
    drafted = await admin.browser.post(
        "/api/entries/drafts", json={"text": "kopi 10rb"}, headers=admin.change_headers()
    )
    assert drafted.status_code == 200, drafted.text
    history = "/api/admin/activity/history"
    everything = (await admin.browser.get(history)).json()["requests"]
    only_ai = (await admin.browser.get(history, params={"only_ai": "true"})).json()["requests"]
    share = (await admin.browser.get("/api/admin/activity", params={"hours": 1})).json()["ai_share"]
    assert (len(everything), only_ai) == (1, [])  # a draft is not a question
    assert (share["drafts"], share["drafts_with_ai"]) == (1, 0)  # "kopi" is on the lists
