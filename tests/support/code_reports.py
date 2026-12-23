"""Ava with sign-in code reports switched on (D97, D98): Rina's account on Telegram with her
email, a fake sender keeping each code email, and alerts kept in a list."""

import base64
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime

import httpx
from sqlalchemy import select

from ava.content.account_tables import email_codes
from ava.reports.reference import FiledReport
from ava.signin.code_reports import CodeReport, report_code
from ava.signin.email_codes import email_code_key
from ava.signin.email_sender import FakeEmailSender

from ..conftest import Databases
from .ava_client import MASTER_KEY, admin_headers, ava_client, headers
from .report_fakes import TEST_VERSION, RecordedAlerts, reports_on
from .whatsapp_people import add_email, ready_person

RINA = "rina@example.com"
WHAT_HAPPENED = "I never asked for this code and I wasn't signing in"
CODE_KEY = email_code_key(base64.b64decode(MASTER_KEY))  # as Ava derives it from the setting


@dataclass
class CodeReports:
    """Ava's code, report and inbox routes, with the fake sender's inbox."""

    client: httpx.AsyncClient
    sender: FakeEmailSender
    alerts: RecordedAlerts
    databases: Databases
    user_id: uuid.UUID  # Rina's account, on Telegram, with her email

    async def ask_code(self, email: str = RINA) -> httpx.Response:
        return await self.client.post("/v1/email-codes", json={"email": email}, headers=headers())

    async def report(self, token: str, text: str = WHAT_HAPPENED) -> httpx.Response:
        body = {"token": token, "text": text}
        return await self.client.post("/v1/email-code-reports", json=body, headers=headers())

    async def redeem(self, code: str) -> httpx.Response:
        body = {"email": RINA, "code": code}
        return await self.client.post("/v1/email-codes/redeem", json=body, headers=headers())

    def last_token(self) -> str:
        token = self.sender.sent[-1].report_token
        assert token is not None, "reports are on, so every code email carries a token"
        return token

    async def report_at(self, token: str, now: datetime) -> FiledReport | None:
        """The report as if made at `now`, for the clock-dependent cases."""
        async with self.databases.app.begin() as connection:
            return await report_code(
                connection, CODE_KEY, CodeReport(token, WHAT_HAPPENED), now, TEST_VERSION
            )

    async def pauses(self) -> list[datetime | None]:
        async with self.databases.app.connect() as connection:
            rows = await connection.execute(select(email_codes.c.paused_until))
        return [row.paused_until for row in rows]

    async def inbox(self, reference: str | None = None) -> list[dict[str, object]]:
        params = {} if reference is None else {"reference": reference}
        listed = await self.client.get("/v1/admin/reports", params=params, headers=admin_headers())
        return listed.json()["reports"]

    async def answer(
        self, report_id: object, reply: str, reason: str | None = None
    ) -> httpx.Response:
        body = {"reply": reply} if reason is None else {"reply": reply, "reason": reason}
        return await self.client.post(
            f"/v1/admin/reports/{report_id}/reply", json=body, headers=admin_headers()
        )


@asynccontextmanager
async def code_reports(databases: Databases) -> AsyncGenerator[CodeReports]:
    user_id = await ready_person(databases.app)
    await add_email(databases.app, user_id, RINA)
    sender = FakeEmailSender()
    alerts = RecordedAlerts()
    async with ava_client(databases.app, email_sender=sender, reports=reports_on(alerts)) as client:
        yield CodeReports(client, sender, alerts, databases, user_id)
