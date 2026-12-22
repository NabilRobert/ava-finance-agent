"""Signing out everywhere, and the sign-in notice that offers it (2.2,
src/ava/signin/web_sessions.py, src/web/signin_notice.py).

A copied cookie used to work for its whole week. Now "sign out everywhere" sets the
person's "signed out before" time, and Ava refuses any session that signed in earlier.
Sessions are moved back in time by patching `web.sessions.time`, since the cookie keeps
whole seconds and a session from the very second of the sign-out survives on purpose.
"""

import time
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import func, select

import web.sessions as sessions
from ava.agreement import CURRENT_VERSION
from ava.content.agreement_tables import agreement_acceptances
from tests.conftest import Databases
from tests.support.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, web_for

CHROME_ON_MAC = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


async def _sign_in_a_minute_ago(web: Web, monkeypatch: pytest.MonkeyPatch) -> None:
    earlier = time.time() - 60
    with monkeypatch.context() as patch:
        patch.setattr(sessions.time, "time", lambda: earlier)
        await web.sign_in(ADMIN_TELEGRAM_ID)


async def test_signing_out_everywhere_ends_a_copied_cookie(
    web: Web, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _sign_in_a_minute_ago(web, monkeypatch)
    async with web.copied_browser() as other:
        assert (await other.get("/api/daily-summary")).status_code == 200
        ended = await web.browser.post("/api/sessions/end", headers=web.change_headers())
        refused = await other.get("/api/daily-summary")
        me = (await other.get("/api/me")).json()
    assert ended.status_code == 200
    assert refused.status_code == 401
    assert me["signed_in"] is False


async def _acceptances(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        count = await connection.scalar(select(func.count()).select_from(agreement_acceptances))
    return count or 0


async def test_an_ended_session_cannot_accept_the_agreement(
    web: Web, databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bug 60: consent is given in the person's name, so a copied cookie that was signed out
    everywhere mustn't give it, even when a newer agreement is owed."""
    await _sign_in_a_minute_ago(web, monkeypatch)
    async with web.copied_browser() as other:
        await web.browser.post("/api/sessions/end", headers=web.change_headers())
        async with databases.owner.begin() as connection:
            await connection.execute(agreement_acceptances.delete())  # a newer one is owed
        body = {"version": CURRENT_VERSION}
        accepted = await other.post("/api/agreement", json=body, headers=web.change_headers())
    assert accepted.status_code == 401
    assert await _acceptances(databases) == 0


async def test_the_browser_that_signs_out_everywhere_is_signed_out_too(
    web: Web, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _sign_in_a_minute_ago(web, monkeypatch)
    await web.browser.post("/api/sessions/end", headers=web.change_headers())
    assert (await web.browser.get("/api/me")).json()["signed_in"] is False


async def test_signing_in_again_after_signing_out_everywhere_works(
    web: Web, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _sign_in_a_minute_ago(web, monkeypatch)
    await web.browser.post("/api/sessions/end", headers=web.change_headers())
    await web.sign_in(ADMIN_TELEGRAM_ID)
    assert (await web.browser.get("/api/daily-summary")).status_code == 200


async def test_a_sign_in_tells_the_person_on_telegram_with_not_me(web: Web) -> None:
    web.browser.headers["User-Agent"] = CHROME_ON_MAC
    await web.sign_in(ADMIN_TELEGRAM_ID)
    [(telegram_id, text, buttons)] = web.told_with_buttons
    [[button]] = buttons.inline_keyboard
    assert telegram_id == ADMIN_TELEGRAM_ID
    assert "Chrome on Mac OS X" in text
    assert button.callback_data == "notme"


async def test_a_newcomer_who_has_not_accepted_gets_no_notice(web: Web) -> None:
    await web.sign_in(ADMIN_TELEGRAM_ID, accept=False)
    assert web.told_with_buttons == []
