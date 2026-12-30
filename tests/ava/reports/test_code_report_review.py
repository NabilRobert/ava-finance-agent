"""A sign-in code report in the admin's reports inbox (D97, D98): it arrives with the
owner's words and its own reference, and alerts the admin without the words; the admin
finds it by its reference, and approves or rejects it, always with a reason, which only a
code report takes; rejecting lifts the pause; the reason goes to the inbox's own account,
and only an inbox on an account can report at all."""

import uuid
from collections.abc import AsyncGenerator

import pytest

from ava.reports.notices import DueReply, owed_replies
from ava.reports.vocabulary import ReplyKey, ReportKind

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.code_reports import RINA, WHAT_HAPPENED, CodeReports, code_reports
from ...support.email_people import ask_add_code
from ...support.whatsapp_people import (
    TELEGRAM_ID,
    add_email,
    connect_directly,
    new_lid,
    ready_person,
)

NEW_INBOX = "fresh@example.com"  # on no account yet
STRANGER_TELEGRAM_ID = 777  # anyone but Rina
REASON = "We saw several codes asked for your address from one place."


@pytest.fixture
async def reports(databases: Databases) -> AsyncGenerator[CodeReports]:
    async with code_reports(databases) as ready:
        yield ready


async def _reported(reports: CodeReports) -> str:
    """Rina asks for a code, reports it, and the id of the code report in the inbox."""
    await reports.ask_code()
    await reports.report(reports.last_token())
    [listed] = await reports.inbox()
    return str(listed["report_id"])


async def test_a_code_report_waits_in_the_inbox_with_the_owners_words(
    reports: CodeReports,
) -> None:
    await _reported(reports)
    [listed] = await reports.inbox()
    assert (listed["kind"], listed["channel"], listed["status"]) == ("code", "email", "new")
    assert (listed["text"], listed["user_id"]) == (WHAT_HAPPENED, str(reports.user_id))
    assert (listed["replies"], listed["reasoned_replies"]) == (
        ["approved", "rejected"],
        ["approved", "rejected"],
    )


async def test_the_admin_is_alerted_without_the_words_or_the_address(
    reports: CodeReports,
) -> None:
    await _reported(reports)
    [alert] = reports.alerts.sent
    assert "sign-in code" in alert
    assert WHAT_HAPPENED not in alert
    assert RINA not in alert


async def test_a_decision_needs_a_reason(reports: CodeReports) -> None:
    report_id = await _reported(reports)
    refused = await reports.answer(report_id, "approved")
    assert (refused.status_code, refused.json()) == (422, {"detail": "reason_needed"})


async def test_approving_keeps_the_pause_and_names_who_to_tell(reports: CodeReports) -> None:
    report_id = await _reported(reports)
    approved = await reports.answer(report_id, "approved", REASON)
    assert approved.status_code == 200, approved.text
    sent = approved.json()
    assert (sent["telegram_user_id"], sent["reason"]) == (TELEGRAM_ID, REASON)
    reports.sender.sent.clear()
    await reports.ask_code()
    assert reports.sender.sent == []


async def test_rejecting_lifts_the_pause_at_once(reports: CodeReports) -> None:
    report_id = await _reported(reports)
    rejected = await reports.answer(report_id, "rejected", REASON)
    assert rejected.status_code == 200, rejected.text
    reports.sender.sent.clear()
    await reports.ask_code()
    assert len(reports.sender.sent) == 1


async def test_a_reason_on_a_bug_reports_reply_is_refused(reports: CodeReports) -> None:
    """A fixed reply takes no words of the admin's (D98); their own reply is its own choice."""
    body = {"kind": "bug", "text": "The chart is blank", "channel": "telegram"}
    sent = await reports.client.post(
        f"/v1/people/{reports.user_id}/reports", json=body, headers=headers()
    )
    refused = await reports.answer(sent.json()["report_id"], "fixed", REASON)
    assert (refused.status_code, refused.json()) == (422, {"detail": "reason_unused"})


async def test_a_code_report_is_decided_never_answered_in_own_words(reports: CodeReports) -> None:
    report_id = await _reported(reports)
    refused = await reports.answer(report_id, "custom", REASON)
    assert (refused.status_code, refused.json()) == (422, {"detail": "reply_does_not_fit"})


async def test_a_person_cannot_send_a_code_report_from_a_chat(reports: CodeReports) -> None:
    body = {"kind": "code", "text": "I never asked", "channel": "email"}
    refused = await reports.client.post(
        f"/v1/people/{reports.user_id}/reports", json=body, headers=headers()
    )
    assert refused.status_code == 422
    assert await reports.inbox() == []


async def test_an_inbox_on_no_account_gets_no_report_link(reports: CodeReports) -> None:
    """Only account holders can report (D97): a stranger asked Account to add a new address,
    and its email says it can be ignored instead."""
    stranger_id = await ready_person(reports.databases.app, STRANGER_TELEGRAM_ID, None)
    await ask_add_code(reports.client, stranger_id, NEW_INBOX)
    assert reports.sender.sent[-1].report_token is None


async def test_each_report_keeps_its_own_reference_and_the_inbox_finds_it(
    reports: CodeReports,
) -> None:
    await reports.ask_code()
    await reports.ask_code()  # two emails, two links
    first_token, second_token = [email.report_token or "" for email in reports.sender.sent]
    first = (await reports.report(first_token)).json()["reference"]
    second = (await reports.report(second_token)).json()["reference"]
    assert first != second
    found = await reports.inbox(reference=f" #{first.lower()} ")
    assert [listed["reference"] for listed in found] == [first]
    [alert, _] = reports.alerts.sent
    assert f"#{first}" in alert


async def test_a_whatsapp_only_owner_hears_the_reason_with_their_next_message(
    reports: CodeReports,
) -> None:
    user_id = await ready_person(reports.databases.app, None, None)
    await connect_directly(reports.databases.app, user_id, new_lid())
    stranger_id = await ready_person(reports.databases.app, STRANGER_TELEGRAM_ID, None)
    await _report_as(reports, stranger_id, user_id)
    [listed] = await reports.inbox()
    await reports.answer(listed["report_id"], "approved", REASON)
    async with reports.databases.app.begin() as connection:
        due = (await owed_replies(connection, user_id)).replies
    assert due == [DueReply(str(listed["reference"]), ReportKind.CODE, ReplyKey.APPROVED, REASON)]


async def _report_as(reports: CodeReports, asker_id: uuid.UUID, owner_id: uuid.UUID) -> None:
    """The owner's inbox is on their account; someone else asks Account to add it, and the
    owner reports that email."""
    await add_email(reports.databases.app, owner_id, NEW_INBOX)
    await ask_add_code(reports.client, asker_id, NEW_INBOX)
    await reports.report(reports.last_token())
