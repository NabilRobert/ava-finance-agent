"""Reporting a sign-in code nobody asked for, on the web back end (D97): a real report
alerts the admin on Telegram; a used or made-up token gets the same answer and no alert;
and only Yosan's own page may post a report."""

from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest

from ava.signin.email_sender import FakeEmailSender

from ..conftest import Databases
from ..support.web_harness import Web, ava_http, web_for
from ..support.whatsapp_people import add_email, ready_person

RINA = "rina@example.com"
FROM_AVA = {"X-Requested-With": "ava"}
THANKS = {"status": "reported"}


class ReportWeb:
    def __init__(self, web: Web, sender: FakeEmailSender) -> None:
        self.web = web
        self.sender = sender

    async def emailed_token(self) -> str:
        body = {"email": RINA, "turnstile_token": "token-from-the-widget"}
        await self.web.browser.post("/api/login/email/code", json=body, headers=FROM_AVA)
        return self.sender.sent[-1].report_token

    async def report(self, token: str, headers: dict[str, str] = FROM_AVA) -> httpx.Response:
        return await self.web.browser.post(
            "/api/code-reports", json={"token": token}, headers=headers
        )


@pytest.fixture
async def report_web(databases: Databases, tmp_path: Path) -> AsyncGenerator[ReportWeb]:
    await add_email(databases.app, await ready_person(databases.app), RINA)
    sender = FakeEmailSender()
    async with (
        ava_http(databases, tmp_path, email_sender=sender) as ava,
        web_for(ava, is_email_signin_on=True) as web,
    ):
        yield ReportWeb(web, sender)


async def test_a_report_alerts_the_admin_and_answers_thanks(report_web: ReportWeb) -> None:
    reported = await report_web.report(await report_web.emailed_token())
    assert (reported.status_code, reported.json()) == (200, THANKS)
    [notice] = report_web.web.notices
    assert "paused until" in notice
    assert RINA not in notice


async def test_a_used_or_made_up_token_gets_the_same_answer_and_no_alert(
    report_web: ReportWeb,
) -> None:
    token = await report_web.emailed_token()
    await report_web.report(token)
    again = await report_web.report(token)
    made_up = await report_web.report("a-token-nobody-was-sent")
    assert (
        (again.status_code, again.json()) == (made_up.status_code, made_up.json()) == (200, THANKS)
    )
    assert len(report_web.web.notices) == 1  # only the first, real report


async def test_a_report_must_come_from_yosans_own_page(report_web: ReportWeb) -> None:
    refused = await report_web.report(await report_web.emailed_token(), headers={})
    assert refused.status_code == 403
    assert report_web.web.notices == []
