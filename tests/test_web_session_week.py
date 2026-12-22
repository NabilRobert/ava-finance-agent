"""A web session ends a week after signing in with Telegram, however often it's used (D22,
src/web/sessions.py: drop_expired_session). Starlette re-signs the cookie on every answer,
so without this, a session opened every few days, or a copied cookie, would never end.

The clock is moved by patching `web.sessions.time`; the cookie's own signature keeps
real time, so only Yosan's week is tested."""

import time
from collections.abc import AsyncGenerator
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import Request

import web.sessions as sessions
from tests.conftest import Databases
from tests.support.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, web_for

DAY_SECONDS = 24 * 60 * 60


@pytest.fixture
async def admin(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as console:
        await console.sign_in(ADMIN_TELEGRAM_ID)
        yield console


def _days_later(monkeypatch: pytest.MonkeyPatch, days: float) -> None:
    moment = time.time() + days * DAY_SECONDS
    monkeypatch.setattr(sessions.time, "time", lambda: moment)


async def _is_signed_in(web: Web) -> bool:
    return bool((await web.browser.get("/api/me")).json()["signed_in"])


async def test_a_session_used_every_few_days_still_ends_a_week_after_signing_in(
    admin: Web, monkeypatch: pytest.MonkeyPatch
) -> None:
    _days_later(monkeypatch, 6)
    assert await _is_signed_in(admin)
    _days_later(monkeypatch, 8)
    assert not await _is_signed_in(admin)


async def test_a_change_after_the_week_is_refused(
    admin: Web, monkeypatch: pytest.MonkeyPatch
) -> None:
    _days_later(monkeypatch, 8)
    refused = await admin.browser.post(
        "/api/daily-summary", json={"is_enabled": True}, headers=admin.change_headers()
    )
    assert refused.status_code == 401


def test_a_session_from_before_the_sign_in_time_was_kept_is_dropped() -> None:
    old_cookie = {"user_id": "u1", "telegram_user_id": 7, "csrf_token": "t"}
    request = SimpleNamespace(session=old_cookie)
    sessions.drop_expired_session(cast(Request, request))
    assert old_cookie == {}
