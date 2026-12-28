"""The username through the web back end (D144): /api/me asks for one after the agreement,
a save goes to Ava with the page's CSRF token, and checks and saves share one limit per
person."""

import uuid
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

import web.routes.usernames as usernames

from ..conftest import Databases
from ..support.web_harness import Web, ava_http, web_for

PERSON_ID = 4343


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


async def test_a_newcomer_is_asked_for_a_username_until_one_is_saved(web: Web) -> None:
    await web.sign_in(PERSON_ID)
    before = (await web.browser.get("/api/me")).json()
    name = f"w{uuid.uuid4().hex[:12]}"
    saved = await web.browser.post(
        "/api/username", json={"username": name}, headers=web.change_headers()
    )
    after = (await web.browser.get("/api/me")).json()
    assert (before["needs_username"], before["yosan_username"]) == (True, None)
    assert saved.json()["outcome"] == "set"
    assert (after["needs_username"], after["yosan_username"]) == (False, name)


async def test_a_save_without_the_page_token_is_refused(web: Web) -> None:
    await web.sign_in(PERSON_ID)
    saved = await web.browser.post("/api/username", json={"username": "citra"})
    assert saved.status_code == 403


async def test_nobody_signed_out_can_check_a_name(web: Web) -> None:
    checked = await web.browser.get("/api/username/check", params={"name": "citra"})
    assert checked.status_code == 401


async def test_checks_past_the_limit_wait(web: Web, monkeypatch: pytest.MonkeyPatch) -> None:
    await web.sign_in(PERSON_ID)
    monkeypatch.setattr(usernames, "_try_limit", usernames.RateLimitItemPerMinute(2))
    statuses = [
        (await web.browser.get("/api/username/check", params={"name": "citra"})).status_code
        for _ in range(3)
    ]
    assert statuses == [200, 200, usernames.TOO_MANY_TRIES]


async def test_saves_share_the_checks_limit_so_they_list_no_names(
    web: Web, monkeypatch: pytest.MonkeyPatch
) -> None:
    await web.sign_in(PERSON_ID)
    monkeypatch.setattr(usernames, "_try_limit", usernames.RateLimitItemPerMinute(2))
    await web.browser.get("/api/username/check", params={"name": "citra"})
    statuses = [
        (
            await web.browser.post(
                "/api/username", json={"username": "citra"}, headers=web.change_headers()
            )
        ).status_code
        for _ in range(2)
    ]
    assert statuses == [200, usernames.TOO_MANY_TRIES]
