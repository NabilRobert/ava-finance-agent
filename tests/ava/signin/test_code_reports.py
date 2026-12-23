"""Reporting a sign-in code nobody asked for, through Ava's routes (D97): a report pauses
codes to that inbox for a day and ends its live code; a used, expired or made-up token
changes nothing and gets the same answer; and a paused inbox answers like any other
(bug 80's never-reveal rule), with nothing sent."""

import base64
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from ava.content.account_tables import email_code_reports, email_codes
from ava.deletion.retention import forget_sign_up_leftovers
from ava.signin.code_reports import REPORT_PAUSE, REPORT_TOKEN_LIFETIME, report_code
from ava.signin.email_codes import email_code_key
from ava.signin.email_sender import FakeEmailSender

from ...conftest import Databases
from ...support.ava_client import MASTER_KEY, ava_client, headers
from ...support.email_people import ask_add_code
from ...support.whatsapp_people import add_email, ready_person

RINA = "rina@example.com"
STRANGER = "nobody@example.com"
STRANGER_TELEGRAM_ID = 777  # anyone but Rina
CODE_KEY = email_code_key(base64.b64decode(MASTER_KEY))  # as Ava derives it from the setting
NEARLY = timedelta(minutes=1)  # the test's own run time, between Ava's clock and the test's


@dataclass
class Reports:
    """Ava's code and report routes, with the fake sender's inbox."""

    client: httpx.AsyncClient
    sender: FakeEmailSender
    databases: Databases
    user_id: uuid.UUID  # Rina's account, on Telegram, with her email

    async def ask_code(self, email: str = RINA) -> httpx.Response:
        return await self.client.post("/v1/email-codes", json={"email": email}, headers=headers())

    async def report(self, token: str) -> httpx.Response:
        body = {"token": token}
        return await self.client.post("/v1/email-code-reports", json=body, headers=headers())

    async def redeem(self, code: str) -> httpx.Response:
        body = {"email": RINA, "code": code}
        return await self.client.post("/v1/email-codes/redeem", json=body, headers=headers())

    def last_token(self) -> str:
        return self.sender.sent[-1].report_token

    async def report_at(self, token: str, now: datetime) -> datetime | None:
        """The report as if made at `now`, for the clock-dependent cases."""
        async with self.databases.app.begin() as connection:
            return await report_code(connection, CODE_KEY, token, now)

    async def pauses(self) -> list[datetime | None]:
        async with self.databases.app.connect() as connection:
            rows = await connection.execute(select(email_codes.c.paused_until))
        return [row.paused_until for row in rows]


@pytest.fixture
async def reports(databases: Databases) -> AsyncGenerator[Reports]:
    user_id = await ready_person(databases.app)
    await add_email(databases.app, user_id, RINA)
    sender = FakeEmailSender()
    async with ava_client(databases.app, email_sender=sender) as client:
        yield Reports(client, sender, databases, user_id)


async def test_a_report_pauses_codes_to_the_inbox_for_a_day(reports: Reports) -> None:
    await reports.ask_code()
    reported = await reports.report(reports.last_token())
    paused_until = datetime.fromisoformat(reported.json()["paused_until"])
    assert reported.status_code == 200
    assert abs(paused_until - (datetime.now(UTC) + REPORT_PAUSE)) < NEARLY
    asked = await reports.ask_code()
    assert asked.status_code == 202
    assert len(reports.sender.sent) == 1  # only the reported email


async def test_a_report_ends_the_reported_code(reports: Reports) -> None:
    await reports.ask_code()
    await reports.report(reports.last_token())
    assert (await reports.redeem(reports.sender.last_code_to(RINA))).status_code == 410


async def test_the_pause_ends_after_a_day(reports: Reports) -> None:
    await reports.ask_code()
    a_day_ago = datetime.now(UTC) - REPORT_PAUSE - NEARLY
    assert await reports.report_at(reports.last_token(), a_day_ago) is not None
    await reports.ask_code()
    assert len(reports.sender.sent) == 2


async def test_a_second_use_changes_nothing_and_answers_the_same(reports: Reports) -> None:
    await reports.ask_code()
    token = reports.last_token()
    first = await reports.report(token)
    paused = await reports.pauses()
    second = await reports.report(token)
    assert second.status_code == first.status_code == 200
    assert second.json() == {"status": "reported", "paused_until": None}
    assert await reports.pauses() == paused


async def test_an_expired_token_changes_nothing(reports: Reports) -> None:
    await reports.ask_code()
    after_a_week = datetime.now(UTC) + REPORT_TOKEN_LIFETIME + NEARLY
    assert await reports.report_at(reports.last_token(), after_a_week) is None
    assert await reports.pauses() == [None]
    await reports.ask_code()
    assert len(reports.sender.sent) == 2


async def test_a_made_up_token_changes_nothing_and_answers_the_same(reports: Reports) -> None:
    await reports.ask_code()
    made_up = await reports.report("a-token-nobody-was-sent")
    assert made_up.status_code == 200
    assert made_up.json() == {"status": "reported", "paused_until": None}
    assert await reports.pauses() == [None]
    await reports.ask_code()
    assert len(reports.sender.sent) == 2


async def test_a_paused_inbox_answers_like_an_unknown_one(reports: Reports) -> None:
    """Bug 80: the same answers and the same limit, and neither is sent anything. Each
    inbox has asked once before, so both have two codes left in the window."""
    await reports.ask_code()
    await reports.ask_code(STRANGER)
    await reports.report(reports.last_token())
    reports.sender.sent.clear()
    paused = [await reports.ask_code() for _ in range(4)]
    unknown = [await reports.ask_code(STRANGER) for _ in range(4)]
    assert [(answer.status_code, answer.json()) for answer in paused] == [
        (answer.status_code, answer.json()) for answer in unknown
    ]
    assert [answer.status_code for answer in paused] == [202, 202, 429, 429]
    assert reports.sender.sent == []


async def test_adding_a_paused_inbox_to_an_account_sends_nothing(reports: Reports) -> None:
    """A signed-in stranger can't keep mailing someone else's inbox through Account."""
    await reports.ask_code()
    await reports.report(reports.last_token())
    reports.sender.sent.clear()
    stranger_id = await ready_person(reports.databases.app, STRANGER_TELEGRAM_ID, None)
    asked = await ask_add_code(reports.client, stranger_id, RINA)
    assert asked.status_code == 202
    assert reports.sender.sent == []


async def test_only_a_hash_of_the_token_is_kept(reports: Reports) -> None:
    await reports.ask_code()
    token = reports.last_token()
    async with reports.databases.app.connect() as connection:
        rows = (await connection.execute(select(email_code_reports))).all()
    [row] = rows
    assert token not in (row.token_hash, row.address_hash)
    assert RINA not in (row.token_hash, row.address_hash)


async def test_the_clean_up_keeps_a_pause_and_forgets_old_tokens(reports: Reports) -> None:
    await reports.ask_code()
    await reports.ask_code()
    await reports.report(reports.last_token())  # the other token stays unused
    in_an_hour = datetime.now(UTC) + timedelta(hours=1)
    after_a_week = datetime.now(UTC) + REPORT_TOKEN_LIFETIME + NEARLY
    async with reports.databases.owner.begin() as connection:
        kept = await forget_sign_up_leftovers(connection, in_an_hour)
        forgotten = await forget_sign_up_leftovers(connection, after_a_week)
    assert (kept.email_codes, kept.report_tokens) == (0, 0)
    assert (forgotten.email_codes, forgotten.report_tokens) == (1, 1)
