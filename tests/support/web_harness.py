"""Ava and its web back end in one process, for the web's tests.

The browser is an httpx client on https://web (the session cookie is
Secure, so plain http would never send it back). Admin notices are
recorded instead of sent. Logins are signed the way Telegram signs them,
written out here rather than with aiogram, so the check is tested against
an independent signer.
"""

import hashlib
import hmac
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

import httpx
from aiogram.types import InlineKeyboardMarkup
from pydantic_ai.messages import ToolReturnPart

from ava.agreement import CURRENT_VERSION
from ava.api.app import create_app
from ava.payments.setup import PaymentsSetup
from ava.settings import AvaSettings
from ava.signin.email_sender import EmailSender
from web.app import create_web_app
from web.messengers import Messengers
from web.settings import WebSettings
from web.turnstile import TurnstileCheck

from ..conftest import Databases
from .ava_client import (
    ADMIN_KEY,
    CALLER_KEY,
    MASTER_KEY,
    OPERATOR_CONTACT,
    OPERATOR_NAME,
)
from .report_fakes import reports_on
from .scripted_model import found_entries, scripted_model, services_with
from .sheet_api_client import services_like
from .sheet_fakes import FakeSheets

BOT_TOKEN = "42:TEST-WEB-TOKEN"
SESSION_SECRET = "test-session-secret-at-least-32-bytes-long"
ADMIN_TELEGRAM_ID = 9000
SECRETS = (BOT_TOKEN, CALLER_KEY, ADMIN_KEY, SESSION_SECRET)


def signed_login(telegram_id: int, age_seconds: int = 0) -> dict[str, str | int]:
    """Login widget data as Telegram would send it, signed with the bot's token."""
    data: dict[str, str | int] = {
        "id": telegram_id,
        "first_name": "Tester",
        "username": f"tester{telegram_id}",
        "auth_date": int(time.time()) - age_seconds,
    }
    check_string = "\n".join(f"{key}={data[key]}" for key in sorted(data))
    secret = hashlib.sha256(BOT_TOKEN.encode()).digest()
    data["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return data


# (Telegram id, text, buttons) of one message with buttons.
type Told = tuple[int, str, InlineKeyboardMarkup]


@dataclass
class Web:
    browser: httpx.AsyncClient
    ava: httpx.AsyncClient
    notices: list[str] = field(default_factory=list[str])
    csrf_token: str = ""
    # (Telegram id, language) of each first setup sent on approval (D43).
    setups_sent: list[tuple[int, str | None]] = field(default_factory=list[tuple[int, str | None]])
    # (Telegram id, text) of each line sent to one person, such as a fix notice.
    told: list[tuple[int, str]] = field(default_factory=list[tuple[int, str]])
    browser_transport: httpx.AsyncBaseTransport | None = None
    # (Telegram id, text, buttons) of each message with buttons, such as a sign-in notice.
    told_with_buttons: list[Told] = field(default_factory=list[Told])

    def copied_browser(self) -> httpx.AsyncClient:
        """Another browser holding this one's cookie, as a copied cookie would be."""
        return httpx.AsyncClient(
            transport=self.browser_transport, base_url="https://web", cookies=self.browser.cookies
        )

    async def sign_in(self, telegram_id: int, accept: bool = True) -> dict[str, object]:
        """Signs in from Create an account (a known account signs in from either way), and
        accepts the agreement as a newcomer would (D35) unless told not to."""
        response = await self.browser.post(
            "/api/login?sign_up=true",
            json=signed_login(telegram_id),
            headers={"X-Requested-With": "ava"},
        )
        body = response.json()
        self.csrf_token = str(body.get("csrf_token", ""))
        if accept and body.get("status") == "unregistered":
            accepted = await self.accept_agreement()
            body = {**body, "status": accepted.json()["status"]}
        return body

    async def accept_agreement(self, version: int = CURRENT_VERSION) -> httpx.Response:
        return await self.browser.post(
            "/api/agreement", json={"version": version}, headers=self.change_headers()
        )

    def change_headers(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.csrf_token}


def _answer(results: list[ToolReturnPart]) -> str:
    entries = found_entries(results)
    return f"You have {len(entries)} entries."


@asynccontextmanager
async def ava_http(
    databases: Databases,
    files_dir: Path,
    sheets: FakeSheets | None = None,
    email_sender: EmailSender | None = None,
    is_web_signup_on: bool = False,
    is_reports_on: bool = False,
    whatsapp_number: str | None = None,
    payments: PaymentsSetup | None = None,
) -> AsyncGenerator[httpx.AsyncClient]:
    """With `sheets`, Yosan has a Google key and FakeSheets is its Google (A6a). With
    `email_sender` (a FakeEmailSender), email codes go there (D74). Web sign-up (D94) is
    set here either way, so a developer's .env can't switch it on in a test. With
    `whatsapp_number`, Yosan has that number (WhatsApp on, D70) and Account shows its row;
    None leaves the settings' number (AVA_WHATSAPP_NUMBER, which tests set) as it is.
    Plans (their start day, D129) and the account to pay to (D133) are off unless `payments`
    is given, whatever a .env says."""
    settings = AvaSettings(
        caller_key=CALLER_KEY,
        admin_key=ADMIN_KEY,
        master_key=MASTER_KEY,
        files_dir=files_dir,
        operator_name=OPERATOR_NAME,
        operator_contact=OPERATOR_CONTACT,
    )
    plans = payments or PaymentsSetup()
    services = replace(services_with(scripted_model({}, _answer)), plans_start_on=plans.starts_on)
    ava = create_app(settings, databases.app, services)
    if sheets is not None:
        sheets.add_template()
        ava.state.ava = replace(ava.state.ava, sheet=services_like(sheets))
    ava.state.ava = replace(
        ava.state.ava,
        email_sender=email_sender,
        is_web_signup_on=is_web_signup_on,
        reports=reports_on() if is_reports_on else None,
        payments=plans,
    )
    if whatsapp_number is not None:
        ava.state.ava = replace(ava.state.ava, whatsapp_number=whatsapp_number)
    transport = httpx.ASGITransport(app=ava)
    async with httpx.AsyncClient(transport=transport, base_url="http://ava") as http:
        yield http


def web_settings(
    *,
    is_email_signin_on: bool = False,
    is_web_signup_on: bool = False,
    is_reports_on: bool = False,
    plans_start_on: date | None = None,
    support_email: str | None = None,
) -> WebSettings:
    return WebSettings.model_validate(
        {
            "TELEGRAM_BOT_TOKEN": BOT_TOKEN,
            "TELEGRAM_BOT_USERNAME": "ava_test_bot",
            "AVA_ADMIN_TELEGRAM_ID": ADMIN_TELEGRAM_ID,
            "AVA_CALLER_KEY": CALLER_KEY,
            "AVA_ADMIN_KEY": ADMIN_KEY,
            "WEB_SESSION_SECRET": SESSION_SECRET,
            "WEB_STATIC_DIR": "does-not-exist",
            # Set here, or a developer's .env (false for local http) would leak into tests.
            "WEB_COOKIE_SECURE": True,
            "EMAIL_SIGNIN_ON": is_email_signin_on,
            "WEB_SIGNUP_ON": is_web_signup_on,
            "REPORTS_ON": is_reports_on,
            # Set here, None included, so a developer's .env can't switch plans on (D135).
            "PLANS_START_ON": plans_start_on,
            "AVA_OPERATOR_CONTACT": support_email,
        }
    )


async def passing_turnstile(_token: str, _visitor: str | None) -> bool:
    return True


@asynccontextmanager
async def web_for(
    ava: httpx.AsyncClient,
    check_turnstile: TurnstileCheck = passing_turnstile,
    *,
    is_email_signin_on: bool = False,
    is_web_signup_on: bool = False,
    is_reports_on: bool = False,
    plans_start_on: date | None = None,
    support_email: str | None = None,
) -> AsyncGenerator[Web]:
    """Turnstile passes unless the test hands in its own check; the email routes answer
    only with `is_email_signin_on`, as on a server with EMAIL_SIGNIN_ON set, and an email
    on no account opens one only with `is_web_signup_on` too (WEB_SIGNUP_ON, D94)."""
    settings = web_settings(
        is_email_signin_on=is_email_signin_on,
        is_web_signup_on=is_web_signup_on,
        is_reports_on=is_reports_on,
        plans_start_on=plans_start_on,
        support_email=support_email,
    )
    notices: list[str] = []
    setups_sent: list[tuple[int, str | None]] = []

    async def record(text: str, _buttons: InlineKeyboardMarkup) -> None:
        notices.append(text)

    async def record_setup(telegram_user_id: int, language: str | None) -> None:
        setups_sent.append((telegram_user_id, language))

    told: list[tuple[int, str]] = []

    async def record_told(telegram_user_id: int, text: str) -> None:
        told.append((telegram_user_id, text))

    with_buttons: list[Told] = []

    async def record_buttons(
        telegram_user_id: int, text: str, buttons: InlineKeyboardMarkup
    ) -> None:
        with_buttons.append((telegram_user_id, text, buttons))

    messengers = Messengers(record_setup, record_told, record_buttons)
    app = create_web_app(settings, ava, record, messengers, check_turnstile)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://web") as browser:
        yield Web(
            browser,
            ava,
            notices,
            setups_sent=setups_sent,
            told=told,
            told_with_buttons=with_buttons,
            browser_transport=transport,
        )


async def approve_everyone(admin: Web) -> None:
    """The admin approves every business waiting and, as the owner of their own businesses,
    lets in everyone waiting to join them. People need no approval since open sign-up (D78)."""
    waiting = (await admin.browser.get("/api/admin/approvals")).json()
    for business in waiting["businesses"]:
        path = f"/api/admin/approvals/businesses/{business['business_id']}"
        decided = await admin.browser.post(
            path, json={"approve": True}, headers=admin.change_headers()
        )
        assert decided.status_code == 200
    for business in (await admin.browser.get("/api/businesses")).json()["businesses"]:
        await _let_in_joiners(admin, str(business["business_id"]))


async def _let_in_joiners(owner: Web, business_id: str) -> None:
    listed = await owner.browser.get(f"/api/businesses/{business_id}/join-requests")
    if listed.status_code != 200:
        return  # not this person's business to decide on
    for joiner in listed.json()["join_requests"]:
        path = f"/api/businesses/{business_id}/members/{joiner['user_id']}"
        decided = await owner.browser.post(
            path, json={"approve": True}, headers=owner.change_headers()
        )
        assert decided.status_code == 200


async def sign_in_approved(web: Web, admin: Web, telegram_id: int) -> None:
    await web.sign_in(telegram_id)
    await approve_everyone(admin)


async def save_by_form(web: Web, name: str = "Sewa", amount: int = 500_000) -> dict[str, object]:
    """An entry saved the way the web's form saves one: a draft, then its confirmation."""
    form = {"transaction_name": name, "amount_minor": amount, "occurred_on": "2026-11-20"}
    draft = await web.browser.post(
        "/api/entries/drafts/form", json=form, headers=web.change_headers()
    )
    saved = await web.browser.post(
        f"/api/entries/drafts/{draft.json()['draft_id']}/confirm",
        json={},
        headers=web.change_headers(),
    )
    return saved.json()
