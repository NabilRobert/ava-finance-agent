"""Web sign-up on the web back end (D94): with WEB_SIGNUP_ON, a right code for an inbox on
no account starts a newcomer session; accepting the agreement opens the pending account
and a real session; Connect Telegram then lets them in, and until then the page can sign
out or cancel the sign-up (bug 111). Off, on either side, nothing opens.
"""

import time
from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from ava.agreement import CURRENT_VERSION
from ava.content.tables import users
from ava.signin.email_sender import FakeEmailSender
from web import sessions
from web.app import SESSION_COOKIE

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.web_harness import Web, ava_http, web_for

NEWCOMER = "dewi@example.com"
FROM_AVA = {"X-Requested-With": "ava"}
TELEGRAM_ID = 5151


class SignUpWeb:
    def __init__(self, web: Web, sender: FakeEmailSender, databases: Databases) -> None:
        self.web = web
        self.sender = sender
        self.databases = databases

    async def prove_inbox(self) -> httpx.Response:
        """Asks for a code and types it back, as the code page does."""
        body = {"email": NEWCOMER, "turnstile_token": "token-from-the-widget"}
        await self.web.browser.post("/api/login/email/code", json=body, headers=FROM_AVA)
        typed = {"email": NEWCOMER, "code": self.sender.last_code_to(NEWCOMER)}
        answer = await self.web.browser.post("/api/login/email", json=typed, headers=FROM_AVA)
        self.web.csrf_token = str(answer.json().get("csrf_token", ""))
        return answer

    async def me(self) -> dict[str, object]:
        return (await self.web.browser.get("/api/me")).json()

    async def people(self) -> int:
        async with self.databases.owner.connect() as connection:
            return await connection.scalar(select(func.count()).select_from(users)) or 0


async def _sign_up_web(
    databases: Databases, tmp_path: Path, *, is_ava_on: bool = True, is_web_on: bool = True
) -> AsyncGenerator[SignUpWeb]:
    sender = FakeEmailSender()
    async with AsyncExitStack() as stack:
        ava = await stack.enter_async_context(
            ava_http(databases, tmp_path, email_sender=sender, is_web_signup_on=is_ava_on)
        )
        web = await stack.enter_async_context(
            web_for(ava, is_email_signin_on=True, is_web_signup_on=is_web_on)
        )
        yield SignUpWeb(web, sender, databases)


@pytest.fixture
async def on(databases: Databases, tmp_path: Path) -> AsyncGenerator[SignUpWeb]:
    async for sign_up in _sign_up_web(databases, tmp_path):
        yield sign_up


async def _bot_connects(web: Web) -> None:
    """Connect Telegram: the page's link, then what the bot sends when Connect is tapped."""
    link = await web.browser.post("/api/account/telegram", headers=web.change_headers())
    token = str(link.json()["url"]).rsplit("connect_", 1)[1]
    who = {"token": token, "telegram_user_id": TELEGRAM_ID}
    await web.ava.post("/v1/chat-connect/claim", json=who, headers=headers())
    confirm = {**who, "approve": True, "display_name": "Dewi"}
    await web.ava.post("/v1/chat-connect/confirm", json=confirm, headers=headers())


async def test_a_new_inbox_signs_up_then_connects_telegram_and_is_let_in(on: SignUpWeb) -> None:
    before = await on.people()
    proven = await on.prove_inbox()
    assert proven.json()["status"] == "unregistered"
    newcomer = await on.me()
    assert (newcomer["status"], newcomer["needs_agreement"]) == ("unregistered", True)
    assert await on.people() == before  # nothing kept before accepting
    accepted = await on.web.accept_agreement()
    assert accepted.json() == {"status": "pending"}
    pending = await on.me()
    assert (pending["status"], pending["has_telegram"]) == ("pending", False)
    assert on.web.notices == []  # the admin hears of them when they connect a chat
    on.web.csrf_token = str(pending["csrf_token"])
    await _bot_connects(on.web)
    let_in = await on.me()
    assert (let_in["status"], let_in["has_telegram"]) == ("approved", True)


async def test_declining_as_a_newcomer_by_email_keeps_nothing(on: SignUpWeb) -> None:
    before = await on.people()
    await on.prove_inbox()
    await on.web.browser.post("/api/logout", headers=on.web.change_headers())
    assert (await on.me())["signed_in"] is False
    assert await on.people() == before


async def test_an_old_agreement_version_opens_nothing(on: SignUpWeb) -> None:
    before = await on.people()
    await on.prove_inbox()
    refused = await on.web.accept_agreement(version=CURRENT_VERSION - 1)
    assert refused.status_code == 409
    assert await on.people() == before
    assert (await on.me())["status"] == "unregistered"  # they can read the new one


async def test_a_proven_inbox_expires_after_its_window(
    on: SignUpWeb, monkeypatch: pytest.MonkeyPatch
) -> None:
    await on.prove_inbox()
    later = time.time() + sessions.SIGNUP_WINDOW_SECONDS + 1
    monkeypatch.setattr(sessions.time, "time", lambda: later)
    assert (await on.web.accept_agreement()).status_code == 401
    assert (await on.me())["signed_in"] is False


async def test_with_the_web_switch_off_a_new_inbox_signs_nobody_in(
    databases: Databases, tmp_path: Path
) -> None:
    """Ava's switch on and the web's off: the code reads as used, as with both off."""
    async for off in _sign_up_web(databases, tmp_path, is_web_on=False):
        assert (await off.prove_inbox()).status_code == 410
        assert (await off.me())["signed_in"] is False


async def test_with_avas_switch_off_a_new_inbox_is_sent_no_code(
    databases: Databases, tmp_path: Path
) -> None:
    async for off in _sign_up_web(databases, tmp_path, is_ava_on=False):
        with pytest.raises(LookupError):
            await off.prove_inbox()
        assert (await off.me())["signed_in"] is False


async def test_switching_sign_up_off_ends_a_newcomer_session(on: SignUpWeb) -> None:
    """A newcomer's proven inbox is no use once WEB_SIGNUP_ON is off: the page signs out."""
    await on.prove_inbox()
    async with web_for(on.web.ava, is_email_signin_on=True) as switched_off:
        switched_off.browser.cookies = on.web.browser.cookies
        switched_off.csrf_token = on.web.csrf_token
        assert (await switched_off.accept_agreement()).status_code == 401
        assert (await switched_off.browser.get("/api/me")).json()["signed_in"] is False


async def _replay_after_sign_out_everywhere(on: SignUpWeb, *, connect_first: bool) -> Web:
    """Bug 85 (bug hunter's repro): the newcomer cookie is copied before accepting, the real
    browser accepts (and maybe connects Telegram), then signs out everywhere; the copy then
    accepts again. Returns the copy's browser."""
    await on.prove_inbox()
    copied = Web(on.web.copied_browser(), on.web.ava, csrf_token=on.web.csrf_token)
    await on.web.accept_agreement()
    on.web.csrf_token = str((await on.me())["csrf_token"])
    if connect_first:
        await _bot_connects(on.web)
        on.web.csrf_token = str((await on.me())["csrf_token"])
    await on.web.browser.post("/api/sessions/end", headers=on.web.change_headers())
    replay = await copied.accept_agreement()
    assert replay.status_code == 410
    return copied


async def test_a_copied_newcomer_cookie_is_dead_after_sign_out_everywhere(on: SignUpWeb) -> None:
    copied = await _replay_after_sign_out_everywhere(on, connect_first=False)
    assert (await copied.browser.get("/api/me")).json()["signed_in"] is False


async def test_a_copied_newcomer_cookie_cannot_reopen_an_approved_account(on: SignUpWeb) -> None:
    copied = await _replay_after_sign_out_everywhere(on, connect_first=True)
    assert (await copied.browser.get("/api/me")).json()["signed_in"] is False
    assert (await copied.browser.get("/api/entries")).status_code == 401


async def _pending(on: SignUpWeb) -> None:
    """Signed up and waiting on Connect Telegram, as the page is after accepting."""
    await on.prove_inbox()
    await on.web.accept_agreement()
    on.web.csrf_token = str((await on.me())["csrf_token"])


async def test_cancelling_a_pending_signup_signs_out_and_frees_the_address(
    on: SignUpWeb,
) -> None:
    """Bug 111: the Connect Telegram page has a way out, and the address can start again."""
    await _pending(on)
    cancelled = await on.web.browser.delete("/api/signup", headers=on.web.change_headers())
    assert cancelled.json() == {"status": "cancelled"}
    assert SESSION_COOKIE not in on.web.browser.cookies  # not only refused by Ava: gone
    assert (await on.me())["signed_in"] is False
    again = await on.prove_inbox()
    assert again.json()["status"] == "unregistered"


async def test_signing_out_of_a_pending_signup_keeps_it_to_resume(on: SignUpWeb) -> None:
    await _pending(on)
    await on.web.browser.post("/api/logout", headers=on.web.change_headers())
    assert (await on.me())["signed_in"] is False
    resumed = await on.prove_inbox()
    assert resumed.json()["status"] == "pending"


async def test_a_connected_account_can_not_cancel_its_signup(on: SignUpWeb) -> None:
    await _pending(on)
    await _bot_connects(on.web)
    refused = await on.web.browser.delete("/api/signup", headers=on.web.change_headers())
    assert refused.status_code == 409
    assert (await on.me())["status"] == "approved"
