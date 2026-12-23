"""Reporting a sign-in code nobody asked for, on the web back end (D97): a report with the
owner's words answers with its reference, and a used or made-up token says the link is
gone; only Yosan's own page may post one; it doesn't exist while reports are off; and the
admin's decision reaches the owner on Telegram with the reference and the reason."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from ava.signin.email_sender import FakeEmailSender
from bot.report_lines import ID, reply_notice

from ..conftest import Databases
from ..support.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, web_for
from ..support.whatsapp_people import TELEGRAM_ID, add_email, ready_person

RINA = "rina@example.com"
FROM_AVA = {"X-Requested-With": "ava"}
GONE = (410, {"detail": "report_link_gone"})
WHAT_HAPPENED = "I wasn't signing in"
REASON = "Someone tried many addresses from one place."


class ReportWeb:
    """Rina's inbox, the report page's browser and the admin's console."""

    def __init__(self, page: Web, console: Web, sender: FakeEmailSender) -> None:
        self.page = page
        self.console = console
        self.sender = sender

    async def emailed_token(self) -> str:
        body = {"email": RINA, "turnstile_token": "token-from-the-widget"}
        await self.page.browser.post("/api/login/email/code", json=body, headers=FROM_AVA)
        token = self.sender.sent[-1].report_token
        assert token is not None, "reports are on, so the email carries a token"
        return token

    async def report(self, token: str, headers: dict[str, str] = FROM_AVA) -> tuple[int, object]:
        body = {"token": token, "text": WHAT_HAPPENED}
        reported = await self.page.browser.post("/api/code-reports", json=body, headers=headers)
        return reported.status_code, reported.json()


@pytest.fixture
async def report_web(databases: Databases, tmp_path: Path) -> AsyncGenerator[ReportWeb]:
    await add_email(databases.app, await ready_person(databases.app), RINA)
    sender = FakeEmailSender()
    async with (
        ava_http(databases, tmp_path, email_sender=sender, is_reports_on=True) as ava,
        web_for(ava, is_email_signin_on=True, is_reports_on=True) as page,
        web_for(ava, is_reports_on=True) as console,
    ):
        await console.sign_in(ADMIN_TELEGRAM_ID)
        yield ReportWeb(page, console, sender)


async def test_a_report_answers_with_its_reference(report_web: ReportWeb) -> None:
    status, answer = await report_web.report(await report_web.emailed_token())
    [listed] = (await report_web.console.browser.get("/api/admin/reports")).json()["reports"]
    assert (status, answer) == (200, {"status": "reported", "reference": listed["reference"]})


async def test_a_used_or_made_up_token_says_the_link_is_gone(report_web: ReportWeb) -> None:
    token = await report_web.emailed_token()
    await report_web.report(token)
    assert await report_web.report(token) == GONE
    assert await report_web.report("a-token-nobody-was-sent") == GONE


async def test_a_report_must_come_from_yosans_own_page(report_web: ReportWeb) -> None:
    status, _ = await report_web.report(await report_web.emailed_token(), headers={})
    assert status == 403


async def test_rejecting_tells_the_owner_on_telegram_with_the_reason(
    report_web: ReportWeb,
) -> None:
    await report_web.report(await report_web.emailed_token())
    console = report_web.console
    [listed] = (await console.browser.get("/api/admin/reports")).json()["reports"]
    answered = await console.browser.post(
        f"/api/admin/reports/{listed['report_id']}/reply",
        json={"reply": "rejected", "reason": REASON},
        headers=console.change_headers(),
    )
    assert answered.status_code == 200, answered.text
    told = reply_notice(ID, str(listed["reference"]), "code", "rejected", REASON)
    assert console.told == [(TELEGRAM_ID, told)]


async def test_the_route_is_gone_while_reports_are_off(
    databases: Databases, tmp_path: Path
) -> None:
    async with (
        ava_http(databases, tmp_path) as ava,
        web_for(ava, is_email_signin_on=True) as page,
    ):
        body = {"token": "any-token", "text": WHAT_HAPPENED}
        refused = await page.browser.post("/api/code-reports", json=body, headers=FROM_AVA)
    assert refused.status_code == 404
