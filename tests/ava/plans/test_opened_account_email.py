"""One email when an approval opens a frozen account (src/ava/payments/decisions.py: approve,
plans/plan_emails.py, bug 281): "active again", which names the paid days; the "approved" one
is marked sent so the person doesn't get two at once. It still goes after midnight, when the
approval came late in the evening (bug 289); a reminder about an end goes only on its day."""

import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select

from ava.content.agreement_tables import agreement_acceptances
from ava.content.payment_tables import payment_requests
from ava.content.reminder_tables import plan_reminders
from ava.payments.decisions import approve
from ava.payments.vocabulary import RequestState
from ava.plans.plan_emails import send_plan_emails
from ava.plans.reminder_kinds import ReminderKind
from ava.signin.email_sender import FakeEmailSender

from ...conftest import Databases
from ...support.payments import STARTS_ON, add_payer
from ...support.plans import JAKARTA, add_paid_period, ask_for_a_renewal

NOW = datetime.now(UTC)


async def _frozen_with_email(databases: Databases) -> tuple[uuid.UUID, str]:
    """Frozen since November 2026 for not paying, with plan emails agreed (v11)."""
    payer = await add_payer(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            agreement_acceptances.insert().values(
                user_id=payer.user_id, version=11, accepted_at=NOW, channel="web"
            )
        )
    return payer.user_id, f"{payer.user_id.hex}@example.test"


async def _approve_their_renewal(
    databases: Databases, user_id: uuid.UUID, now: datetime = NOW
) -> uuid.UUID:
    await ask_for_a_renewal(databases, user_id, RequestState.PROOF_SENT, now)
    async with databases.owner.connect() as connection:
        request_id = await connection.scalar(
            select(payment_requests.c.request_id).where(payment_requests.c.user_id == user_id)
        )
    assert request_id is not None
    async with databases.app.begin() as connection:
        await approve(connection, request_id, now, STARTS_ON)
    return request_id


async def test_an_opened_account_gets_only_the_active_again_email(databases: Databases) -> None:
    user_id, address = await _frozen_with_email(databases)
    request_id = await _approve_their_renewal(databases, user_id)
    sender = FakeEmailSender()
    await send_plan_emails(databases.app, sender, STARTS_ON, NOW)
    assert [email.kind for email in sender.planned if email.to == address] == ["active_again"]
    async with databases.owner.connect() as connection:
        marked = await connection.scalar(
            select(payment_requests.c.approved_emailed_at).where(
                payment_requests.c.request_id == request_id
            )
        )
    assert marked is not None


def _jakarta(day: int, hour: int, minute: int) -> datetime:
    return datetime(2027, 1, day, hour, minute, tzinfo=ZoneInfo(JAKARTA))


async def test_an_approval_at_five_to_midnight_is_still_emailed_after_it(
    databases: Databases,
) -> None:
    user_id, address = await _frozen_with_email(databases)
    await _approve_their_renewal(databases, user_id, _jakarta(20, 23, 55))
    sender = FakeEmailSender()
    await send_plan_emails(databases.app, sender, STARTS_ON, _jakarta(21, 0, 5))
    assert [email.kind for email in sender.planned if email.to == address] == ["active_again"]


async def test_an_end_reminder_from_yesterday_is_still_not_emailed(databases: Databases) -> None:
    user_id, address = await _frozen_with_email(databases)
    await add_paid_period(databases, user_id, date(2026, 12, 24), date(2027, 1, 23))
    async with databases.app.begin() as connection:
        await connection.execute(
            plan_reminders.insert().values(
                user_id=user_id,
                kind=ReminderKind.ENDS_SOON,
                ends_on=date(2027, 1, 23),
                owed_at=_jakarta(20, 23, 55),
                owed_on=date(2027, 1, 20),
            )
        )
    sender = FakeEmailSender()
    await send_plan_emails(databases.app, sender, STARTS_ON, _jakarta(21, 0, 5))
    assert [email for email in sender.planned if email.to == address] == []
