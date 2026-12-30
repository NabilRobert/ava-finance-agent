"""Sending a plan's emails (D138): the reminders owed today, and "your payment was approved".

Ava's reminder loop calls `send_plan_emails` after writing the reminders, while Resend is
set up. An email goes only to someone with an account email who accepted agreement v11 or
newer (D139: that version tells them Yosan emails about their plan), and only while its
words are still true: a reminder on the day it was owed and not taken back by a renewal
(reminder_reads.py), an approval while the request is approved or running, not undone.

At most DAILY_PLAN_EMAILS in any 24 hours, approvals first, then the oldest reminders:
sign-in codes share Resend's small daily quota, and must still get through. The rest wait
for the next round. Each email is claimed before it is sent (its column set), so two of
Ava's processes never send one twice; Resend refusing gives the claim back and goes on to
the next, and REFUSALS_ENDING_A_ROUND in a row end the round. Nothing retries an email
Resend may have sent. The give-up is the time limit: a reminder's own day, a day for an
approval.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final

from sqlalchemy import ColumnElement, Select, Update, exists, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.agreement import PLAN_EMAILS_FROM_VERSION
from ava.agreement.chat_notice import language_of
from ava.content.account_tables import account_emails
from ava.content.agreement_tables import agreement_acceptances
from ava.content.payment_tables import payment_requests
from ava.content.reminder_tables import plan_reminders
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.payments.vocabulary import RequestState
from ava.people.freezing import not_frozen
from ava.plans.last_warning import keep_warning_told
from ava.plans.named_days import NamedDays, named_days_of
from ava.plans.reminder_kinds import PLAN_STARTS, ReminderKind
from ava.plans.reminder_reads import owed_today, still_true_reminders
from ava.plans.unpaid import unpaid_dates
from ava.request.gates import not_pending
from ava.signin.email_sender import (
    EmailSender,
    PlanEmail,
    PlanEmailDays,
    PlanEmailKind,
    SendingRefused,
)

log: Final = logging.getLogger("ava.plans.plan_emails")
DAILY_PLAN_EMAILS: Final = 50  # of Resend's 100 a day; sign-in codes need the rest
# One address Resend refuses goes back and the round goes on; this many in a row looks like a
# used-up quota or no connection, so the round ends there.
REFUSALS_ENDING_A_ROUND: Final = 3
ROOM_WINDOW: Final = timedelta(days=1)
APPROVED_EMAIL_WITHIN: Final = timedelta(days=1)  # later than this, the page has said it
STILL_APPROVED: Final = (RequestState.APPROVED, RequestState.ACTIVE)
EMAIL_KINDS: Final[dict[ReminderKind, PlanEmailKind]] = {
    ReminderKind.ENDS_SOON: "ends_soon",
    ReminderKind.LAST_DAY: "last_day",
    ReminderKind.EXTRA_DAY: "extra_day",
    ReminderKind.LAST_EXTRA_DAY: "last_extra_day",
    ReminderKind.BEFORE_DELETION: "before_deletion",
    ReminderKind.PLAN_STARTED: "plan_started",
    ReminderKind.ACTIVE_AGAIN: "active_again",
}


@dataclass(frozen=True)
class ReminderClaim:
    user_id: uuid.UUID
    kind: ReminderKind
    ends_on: date
    # The day it was owed: a kind comes daily (D160), so yesterday's row is another one.
    owed_on: date


@dataclass(frozen=True)
class ApprovalClaim:
    request_id: uuid.UUID


@dataclass(frozen=True)
class LastWarning:
    """The days a last warning before a deletion names, to keep once it went."""

    user_id: uuid.UUID
    ends_on: date
    days: NamedDays


@dataclass(frozen=True)
class DueEmail:
    email: PlanEmail
    claim: ReminderClaim | ApprovalClaim  # the row whose column says it went
    warning: LastWarning | None = None  # None: any other email


async def send_plan_emails(
    engine: AsyncEngine, sender: EmailSender, starts_on: date, now: datetime
) -> int:
    """One round; how many emails went."""
    async with engine.connect() as connection:
        room = DAILY_PLAN_EMAILS - await _sent_since(connection, now - ROOM_WINDOW)
        if room <= 0:
            return 0
        due = await _approvals_due(connection, now)
        due += await _reminders_due(connection, now, starts_on)
    sent = refused_in_a_row = 0
    for each in due[:room]:
        if not await _is_claimed(engine, each.claim, now):
            continue  # another process took it, or a renewal took it back
        try:
            is_taken = await sender.send_plan(each.email)
        except SendingRefused:
            await _give_back(engine, each.claim)
            refused_in_a_row += 1
            if refused_in_a_row == REFUSALS_ENDING_A_ROUND:
                log.warning("plan_emails_refused sent=%d left=%d", sent, len(due) - sent)
                break
            continue
        sent += 1
        refused_in_a_row = 0
        if is_taken and each.warning is not None:
            await _keep_told(engine, each.warning, now)
    return sent


async def _sent_since(connection: AsyncConnection, since: datetime) -> int:
    reminders = select(func.count()).where(plan_reminders.c.emailed_at >= since)
    approvals = select(func.count()).where(payment_requests.c.approved_emailed_at >= since)
    return (await connection.scalar(reminders) or 0) + (await connection.scalar(approvals) or 0)


def _may_email(user_id: ColumnElement[uuid.UUID]) -> ColumnElement[bool]:
    """Let in, agreed to plan emails (v11 or newer), and neither paused nor waiting to be
    deleted. The one place the agreement rule lives (D139 decides if v11 asks again)."""
    agreed = exists().where(
        agreement_acceptances.c.user_id == user_id,
        agreement_acceptances.c.version >= PLAN_EMAILS_FROM_VERSION,
    )
    let_in = users.c.approval_status == ApprovalStatus.APPROVED  # users is in both queries
    return agreed & let_in & not_frozen(user_id) & not_pending(OwnerKind.USER, user_id)


def _still_timely(now: datetime) -> ColumnElement[bool]:
    """An end's reminder only on the day it was owed: its words say "today". A plan's start
    names both its days, so it stays true for as long as an approval's email does: one owed
    late in the evening, or refused until midnight, still goes (bug 289)."""
    is_a_start = plan_reminders.c.kind.in_(PLAN_STARTS)
    is_recent = plan_reminders.c.owed_at >= now - APPROVED_EMAIL_WITHIN
    return or_(is_a_start & is_recent, ~is_a_start & owed_today(now))


def _reminders_query(
    now: datetime,
) -> Select[uuid.UUID, ReminderKind, date, bool, str, str, date]:
    """Each reminder to email: person, kind, end, whether the free month was used, address,
    language, the day owed."""
    return (
        still_true_reminders(now)
        .add_columns(account_emails.c.email, users.c.language, plan_reminders.c.owed_on)
        .join(account_emails, account_emails.c.user_id == users.c.user_id)
        .where(
            plan_reminders.c.emailed_at.is_(None),
            plan_reminders.c.kind.in_(EMAIL_KINDS),
            _still_timely(now),
            _may_email(users.c.user_id),
        )
        .order_by(plan_reminders.c.owed_at)
    )


async def _keep_told(engine: AsyncEngine, warning: LastWarning, now: datetime) -> None:
    async with engine.begin() as connection:
        await keep_warning_told(connection, warning.user_id, warning.ends_on, warning.days, now)


async def _reminders_due(
    connection: AsyncConnection, now: datetime, starts_on: date
) -> list[DueEmail]:
    due: list[DueEmail] = []
    for row in await connection.execute(_reminders_query(now)):
        kind: ReminderKind = row.kind
        days = await named_days_of(connection, row.user_id, now, starts_on)
        if days is None or (days.deleted_on is None and kind not in PLAN_STARTS):
            continue  # its words name a day there isn't
        email = PlanEmail(
            row.email,
            language_of(row.language),
            EMAIL_KINDS[kind],
            PlanEmailDays(
                row.ends_on,
                unpaid_dates(row.ends_on).frozen_on,
                days.deleted_on,
                row.first_day,
            ),
            is_free_month_used=row.is_free_month_used,
        )
        claim = ReminderClaim(row.user_id, kind, row.ends_on, row.owed_on)
        is_warning = kind == ReminderKind.BEFORE_DELETION
        warning = LastWarning(row.user_id, row.ends_on, days) if is_warning else None
        due.append(DueEmail(email, claim, warning))
    return due


def _approvals_query(now: datetime) -> Select[uuid.UUID, str, str]:
    """Each approved request to email: request, address, language."""
    return (
        select(payment_requests.c.request_id, account_emails.c.email, users.c.language)
        .join(users, users.c.user_id == payment_requests.c.user_id)
        .join(account_emails, account_emails.c.user_id == users.c.user_id)
        .where(
            payment_requests.c.state.in_(STILL_APPROVED),
            payment_requests.c.approved_emailed_at.is_(None),
            payment_requests.c.decided_at >= now - APPROVED_EMAIL_WITHIN,
            _may_email(users.c.user_id),
        )
        .order_by(payment_requests.c.decided_at)
    )


async def _approvals_due(connection: AsyncConnection, now: datetime) -> list[DueEmail]:
    return [
        DueEmail(
            PlanEmail(row.email, language_of(row.language), "approved", None),
            ApprovalClaim(row.request_id),
        )
        for row in await connection.execute(_approvals_query(now))
    ]


async def _is_claimed(
    engine: AsyncEngine, claim: ReminderClaim | ApprovalClaim, now: datetime
) -> bool:
    """Marks it sent, if nobody has and its words are still true; True when this call did.
    Checked again here, as a renewal may have come in since the round read it."""
    async with engine.begin() as connection:
        if not await _is_still_due(connection, claim, now):
            return False
        result = await connection.execute(_marking(claim, now))
    return result.rowcount == 1


async def _is_still_due(
    connection: AsyncConnection, claim: ReminderClaim | ApprovalClaim, now: datetime
) -> bool:
    if isinstance(claim, ApprovalClaim):
        query = _approvals_query(now).where(payment_requests.c.request_id == claim.request_id)
    else:
        query = _reminders_query(now).where(
            plan_reminders.c.user_id == claim.user_id,
            plan_reminders.c.kind == claim.kind,
            plan_reminders.c.ends_on == claim.ends_on,
            plan_reminders.c.owed_on == claim.owed_on,
        )
    return (await connection.execute(query.limit(1))).first() is not None


async def _give_back(engine: AsyncEngine, claim: ReminderClaim | ApprovalClaim) -> None:
    async with engine.begin() as connection:
        await connection.execute(_marking(claim, None))


def _marking(claim: ReminderClaim | ApprovalClaim, at: datetime | None) -> Update:
    """Sets the claim's sent column to `at`: claiming when `at` is a time (only while unset),
    giving it back when `at` is None."""
    if isinstance(claim, ApprovalClaim):
        column = payment_requests.c.approved_emailed_at
        rows = update(payment_requests).where(payment_requests.c.request_id == claim.request_id)
        return rows.where(column.is_(None) if at else column.is_not(None)).values(
            approved_emailed_at=at
        )
    column = plan_reminders.c.emailed_at
    rows = update(plan_reminders).where(
        plan_reminders.c.user_id == claim.user_id,
        plan_reminders.c.kind == claim.kind,
        plan_reminders.c.ends_on == claim.ends_on,
        plan_reminders.c.owed_on == claim.owed_on,
    )
    return rows.where(column.is_(None) if at else column.is_not(None)).values(emailed_at=at)
