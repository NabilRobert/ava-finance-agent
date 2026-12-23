"""Reporting a sign-in code nobody asked for, through Ava's routes (D97): a report pauses
codes to that inbox for a day, ends its live code and answers with the report's
reference; a used, expired or made-up token changes nothing and answers that the link is
gone; a paused inbox answers like any other (bug 80's never-reveal rule), with nothing
sent; and only an inbox on an account, while reports are on, gets a link at all.
The review in the reports inbox is test_code_report_review.py's."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from ava.content.account_tables import email_code_reports
from ava.deletion.retention import forget_sign_up_leftovers
from ava.signin.code_reports import REPORT_PAUSE, REPORT_TOKEN_LIFETIME
from ava.signin.email_sender import FakeEmailSender

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.code_reports import RINA, CodeReports, code_reports
from ...support.email_people import ask_add_code
from ...support.whatsapp_people import add_email, ready_person

STRANGER = "nobody@example.com"
STRANGER_TELEGRAM_ID = 777  # anyone but Rina
NEARLY = timedelta(minutes=1)  # the test's own run time, between Ava's clock and the test's
GONE = (410, {"detail": "report_link_gone"})
CARD_NUMBER_TEXT = "my card 4111 1111 1111 1111 got a code"


@pytest.fixture
async def reports(databases: Databases) -> AsyncGenerator[CodeReports]:
    async with code_reports(databases) as ready:
        yield ready


async def test_a_report_pauses_codes_to_the_inbox_for_a_day(reports: CodeReports) -> None:
    await reports.ask_code()
    reported = await reports.report(reports.last_token())
    assert reported.status_code == 200
    [listed] = await reports.inbox()
    assert reported.json() == {"status": "reported", "reference": listed["reference"]}
    [paused_until] = await reports.pauses()
    assert paused_until is not None
    assert abs(paused_until - (datetime.now(UTC) + REPORT_PAUSE)) < NEARLY
    asked = await reports.ask_code()
    assert asked.status_code == 202
    assert len(reports.sender.sent) == 1  # only the reported email


async def test_a_report_ends_the_reported_code(reports: CodeReports) -> None:
    await reports.ask_code()
    await reports.report(reports.last_token())
    assert (await reports.redeem(reports.sender.last_code_to(RINA))).status_code == 410


async def test_the_pause_ends_after_a_day(reports: CodeReports) -> None:
    await reports.ask_code()
    a_day_ago = datetime.now(UTC) - REPORT_PAUSE - NEARLY
    assert await reports.report_at(reports.last_token(), a_day_ago) is not None
    await reports.ask_code()
    assert len(reports.sender.sent) == 2


async def test_a_second_use_changes_nothing_and_says_the_link_is_gone(
    reports: CodeReports,
) -> None:
    await reports.ask_code()
    token = reports.last_token()
    await reports.report(token)
    paused = await reports.pauses()
    second = await reports.report(token)
    assert (second.status_code, second.json()) == GONE
    assert await reports.pauses() == paused
    assert len(await reports.inbox()) == 1


async def test_an_expired_token_changes_nothing(reports: CodeReports) -> None:
    await reports.ask_code()
    after_a_week = datetime.now(UTC) + REPORT_TOKEN_LIFETIME + NEARLY
    assert await reports.report_at(reports.last_token(), after_a_week) is None
    assert await reports.pauses() == [None]
    await reports.ask_code()
    assert len(reports.sender.sent) == 2


async def test_a_made_up_token_changes_nothing_and_says_the_link_is_gone(
    reports: CodeReports,
) -> None:
    await reports.ask_code()
    made_up = await reports.report("a-token-nobody-was-sent")
    assert (made_up.status_code, made_up.json()) == GONE
    assert await reports.pauses() == [None]
    await reports.ask_code()
    assert len(reports.sender.sent) == 2


async def test_a_paused_inbox_answers_like_an_unknown_one(reports: CodeReports) -> None:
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


async def test_adding_a_paused_inbox_to_an_account_sends_nothing(reports: CodeReports) -> None:
    """A signed-in stranger can't keep mailing someone else's inbox through Account."""
    await reports.ask_code()
    await reports.report(reports.last_token())
    reports.sender.sent.clear()
    stranger_id = await ready_person(reports.databases.app, STRANGER_TELEGRAM_ID, None)
    asked = await ask_add_code(reports.client, stranger_id, RINA)
    assert asked.status_code == 202
    assert reports.sender.sent == []


async def test_only_a_hash_of_the_token_is_kept(reports: CodeReports) -> None:
    await reports.ask_code()
    token = reports.last_token()
    async with reports.databases.app.connect() as connection:
        rows = (await connection.execute(select(email_code_reports))).all()
    [row] = rows
    assert token not in (row.token_hash, row.address_hash)
    assert RINA not in (row.token_hash, row.address_hash)


async def test_the_clean_up_keeps_a_pause_and_forgets_old_tokens(reports: CodeReports) -> None:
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


async def test_a_card_number_in_the_description_is_refused_whatever_the_token(
    reports: CodeReports,
) -> None:
    await reports.ask_code()
    real = await reports.report(reports.last_token(), CARD_NUMBER_TEXT)
    made_up = await reports.report("a-token-nobody-was-sent", CARD_NUMBER_TEXT)
    assert real.status_code == made_up.status_code == 422
    assert await reports.pauses() == [None]
    assert await reports.inbox() == []


async def test_while_reports_are_off_the_email_has_no_link_and_the_route_is_gone(
    databases: Databases,
) -> None:
    await add_email(databases.app, await ready_person(databases.app), RINA)
    sender = FakeEmailSender()
    async with ava_client(databases.app, email_sender=sender) as client:
        await client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
        body = {"token": "any-token", "text": "I never asked"}
        reported = await client.post("/v1/email-code-reports", json=body, headers=headers())
    assert sender.sent[-1].report_token is None
    assert reported.status_code == 404
