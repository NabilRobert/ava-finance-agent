"""A plan's emails (src/ava/plans/plan_emails.py, D138): a reminder owed today and an approval
are emailed once, only to someone who accepted agreement v11 or newer, only while still
true, at most the day's room, approvals first; Resend refusing leaves them for later."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select, update

import ava.plans.plan_emails as plan_emails
from ava.content.account_tables import account_emails
from ava.content.agreement_tables import agreement_acceptances
from ava.content.payment_tables import payment_requests
from ava.content.reminder_tables import plan_reminders
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus
from ava.payments.vocabulary import RequestState
from ava.plans.plan_emails import send_plan_emails
from ava.plans.reminder_kinds import ReminderKind
from ava.signin.email_sender import (
    CodeEmail,
    FakeEmailSender,
    PlanEmail,
    PlanEmailDays,
    SendingRefused,
    WelcomeEmail,
)

from ...conftest import Databases
from ...support.plans import JAKARTA, add_paid_period, ask_for_a_renewal, person_who_joined

NOW = datetime.now(UTC)
TODAY = NOW.astimezone(ZoneInfo(JAKARTA)).date()
STARTS_ON = TODAY - timedelta(days=90)  # long since, so nobody's free month is still running


async def _person(databases: Databases, version: int = 11) -> tuple[uuid.UUID, str]:
    """Someone with an account email who accepted agreement `version`, whose paid month ends
    today; their address."""
    user_id = await person_who_joined(databases, NOW - timedelta(days=40))
    await add_paid_period(databases, user_id, TODAY - timedelta(days=29), TODAY)
    address = f"orang-{user_id.hex[:8]}@example.com"
    async with databases.owner.begin() as connection:
        await connection.execute(
            account_emails.insert().values(
                user_id=user_id, email=address, email_key=address, verified_at=NOW
            )
        )
        await connection.execute(
            agreement_acceptances.insert().values(
                user_id=user_id, version=version, accepted_at=NOW, channel="web"
            )
        )
    return user_id, address


async def _owed(databases: Databases, user_id: uuid.UUID, kind: ReminderKind) -> None:
    async with databases.app.begin() as connection:
        await connection.execute(
            plan_reminders.insert().values(
                user_id=user_id, kind=kind, ends_on=TODAY, owed_at=NOW, owed_on=TODAY
            )
        )


async def _approved(databases: Databases, user_id: uuid.UUID, state: RequestState) -> None:
    await ask_for_a_renewal(databases, user_id, state, NOW)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(payment_requests)
            .where(payment_requests.c.user_id == user_id)
            .values(decided_at=NOW)
        )


async def _send(databases: Databases, sender: FakeEmailSender) -> list[PlanEmail]:
    await send_plan_emails(databases.app, sender, STARTS_ON, NOW)
    return sender.planned


def _to(sent: list[PlanEmail], address: str) -> list[PlanEmail]:
    """Other tests' people may be owed one too: the shared database keeps them."""
    return [email for email in sent if email.to == address]


async def test_a_reminder_owed_today_is_emailed_once(databases: Databases) -> None:
    user_id, address = await _person(databases)
    await _owed(databases, user_id, ReminderKind.LAST_DAY)
    sender = FakeEmailSender()
    await _send(databases, sender)
    sent = _to(await _send(databases, sender), address)
    days = PlanEmailDays(TODAY, TODAY + timedelta(days=4), TODAY + timedelta(days=34))
    assert sent == [PlanEmail(address, "en", "last_day", days)]


@pytest.mark.parametrize("kind", [kind for kind in ReminderKind if kind != "on_gratis"])
async def test_every_reminder_the_chats_tell_is_emailed_too(
    databases: Databases, kind: ReminderKind
) -> None:
    user_id, address = await _person(databases)
    await _owed(databases, user_id, kind)
    sent = _to(await _send(databases, FakeEmailSender()), address)
    assert [email.kind for email in sent] == [kind.value]


async def test_no_email_before_agreement_v11_and_none_marked_sent(databases: Databases) -> None:
    user_id, address = await _person(databases, version=10)
    await _owed(databases, user_id, ReminderKind.LAST_DAY)
    assert _to(await _send(databases, FakeEmailSender()), address) == []
    async with databases.app.connect() as connection:
        emailed = await connection.scalar(
            select(plan_reminders.c.emailed_at).where(plan_reminders.c.user_id == user_id)
        )
    assert emailed is None


async def test_no_reminder_email_once_a_renewal_waits(databases: Databases) -> None:
    user_id, address = await _person(databases)
    await _owed(databases, user_id, ReminderKind.ENDS_SOON)
    await ask_for_a_renewal(databases, user_id, RequestState.PROOF_SENT, NOW)
    assert _to(await _send(databases, FakeEmailSender()), address) == []


async def test_an_approval_is_emailed_once_and_an_undone_one_never(
    databases: Databases,
) -> None:
    approved_id, approved_to = await _person(databases)
    undone_id, undone_to = await _person(databases)
    await _approved(databases, approved_id, RequestState.APPROVED)
    await _approved(databases, undone_id, RequestState.UNDONE)
    sender = FakeEmailSender()
    await _send(databases, sender)
    sent = await _send(databases, sender)
    assert _to(sent, approved_to) == [PlanEmail(approved_to, "en", "approved", None)]
    assert _to(sent, undone_to) == []


async def test_the_days_room_goes_to_approvals_first(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    reminded_id, reminded_to = await _person(databases)
    approved_id, approved_to = await _person(databases)
    await _owed(databases, reminded_id, ReminderKind.LAST_DAY)
    await _approved(databases, approved_id, RequestState.APPROVED)
    await _room_for_one_more(databases, monkeypatch)
    sent = await _send(databases, FakeEmailSender())
    assert (len(_to(sent, approved_to)), len(_to(sent, reminded_to))) == (1, 0)


@dataclass
class RefusingSender:
    """Resend refusing the addresses in `refused`, or every one when it is None."""

    refused: set[str] | None
    asked: list[str] = field(default_factory=list[str])
    sent: list[str] = field(default_factory=list[str])

    async def send_code(self, email: CodeEmail) -> None:
        """Not used here: plan emails only."""

    async def send_welcome(self, email: WelcomeEmail) -> None:
        """Not used here: plan emails only."""

    async def send_plan(self, email: PlanEmail) -> bool:
        self.asked.append(email.to)
        if self.refused is None or email.to in self.refused:
            raise SendingRefused
        self.sent.append(email.to)
        return True


async def test_one_refused_address_holds_back_nobody_behind_it(databases: Databases) -> None:
    first_id, first_to = await _person(databases)
    second_id, second_to = await _person(databases)
    await _owed(databases, first_id, ReminderKind.LAST_DAY)
    await _owed(databases, second_id, ReminderKind.LAST_DAY)
    sender = RefusingSender({first_to})
    await send_plan_emails(databases.app, sender, STARTS_ON, NOW)
    assert (first_to in sender.sent, second_to in sender.sent) == (False, True)


async def test_refusals_in_a_row_end_the_round(databases: Databases) -> None:
    for _ in range(plan_emails.REFUSALS_ENDING_A_ROUND + 1):
        user_id, _ = await _person(databases)
        await _owed(databases, user_id, ReminderKind.LAST_DAY)
    sender = RefusingSender(None)
    await send_plan_emails(databases.app, sender, STARTS_ON, NOW)
    assert len(sender.asked) == plan_emails.REFUSALS_ENDING_A_ROUND


async def test_refusals_with_a_send_between_them_do_not_end_the_round(
    databases: Databases,
) -> None:
    addresses: list[str] = []
    for order in range(2 * plan_emails.REFUSALS_ENDING_A_ROUND):
        user_id, address = await _person(databases)
        addresses.append(address)
        async with databases.app.begin() as connection:
            await connection.execute(
                plan_reminders.insert().values(
                    user_id=user_id,
                    kind=ReminderKind.LAST_DAY,
                    ends_on=TODAY,
                    owed_at=NOW + timedelta(microseconds=order + 1),  # one after another
                    owed_on=TODAY,
                )
            )
    sender = RefusingSender(set(addresses[::2]))  # every other one, starting with the first
    await send_plan_emails(databases.app, sender, STARTS_ON, NOW)
    assert addresses[-1] in sender.sent


async def test_resend_refusing_leaves_the_email_for_the_next_round(databases: Databases) -> None:
    user_id, address = await _person(databases)
    await _owed(databases, user_id, ReminderKind.LAST_DAY)
    sender = FakeEmailSender(is_refusing=True)
    await _send(databases, sender)
    sender.is_refusing = False
    assert len(_to(await _send(databases, sender), address)) == 1


async def test_an_old_reminder_about_the_free_plan_is_not_emailed(databases: Databases) -> None:
    user_id, _ = await _person(databases)
    await _owed(databases, user_id, ReminderKind.ON_GRATIS)
    await _owed(databases, user_id, ReminderKind.LAST_DAY)
    async with databases.app.connect() as connection:
        due = await plan_emails._reminders_due(connection, NOW, STARTS_ON)  # pyright: ignore[reportPrivateUsage] -- the query's own filter
    claims = [each.claim for each in due if isinstance(each.claim, plan_emails.ReminderClaim)]
    kinds = [claim.kind for claim in claims if claim.user_id == user_id]
    assert kinds == [ReminderKind.LAST_DAY]


async def test_two_rounds_at_once_claim_an_email_once(databases: Databases) -> None:
    user_id, _ = await _person(databases)
    await _owed(databases, user_id, ReminderKind.LAST_DAY)
    claim = plan_emails.ReminderClaim(user_id, ReminderKind.LAST_DAY, TODAY, TODAY)
    claims = [await plan_emails._is_claimed(databases.app, claim, NOW) for _ in range(2)]  # pyright: ignore[reportPrivateUsage] -- the race is in the claim itself
    assert claims == [True, False]


async def test_yesterdays_unsent_reminder_leaves_todays_claim_alone(databases: Databases) -> None:
    """A kind comes daily (D160): yesterday's row of it, never sent, is another row."""
    user_id, _ = await _person(databases)
    yesterday = TODAY - timedelta(days=1)
    async with databases.app.begin() as connection:
        await connection.execute(
            plan_reminders.insert().values(
                user_id=user_id,
                kind=ReminderKind.ENDS_SOON,
                ends_on=TODAY + timedelta(days=1),
                owed_at=NOW - timedelta(days=1),
                owed_on=yesterday,
            )
        )
        await connection.execute(
            plan_reminders.insert().values(
                user_id=user_id,
                kind=ReminderKind.ENDS_SOON,
                ends_on=TODAY + timedelta(days=1),
                owed_at=NOW,
                owed_on=TODAY,
            )
        )
    claim = plan_emails.ReminderClaim(
        user_id, ReminderKind.ENDS_SOON, TODAY + timedelta(days=1), TODAY
    )
    assert await plan_emails._is_claimed(databases.app, claim, NOW)  # pyright: ignore[reportPrivateUsage] -- the claim marks one row


async def _room_for_one_more(databases: Databases, monkeypatch: pytest.MonkeyPatch) -> None:
    async with databases.app.connect() as connection:
        already = await plan_emails._sent_since(connection, NOW - timedelta(days=1))  # pyright: ignore[reportPrivateUsage] -- the room is counted the module's own way
    monkeypatch.setattr(plan_emails, "DAILY_PLAN_EMAILS", already + 1)


async def test_a_reminder_already_emailed_takes_no_room(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    earlier_id, _ = await _person(databases)
    later_id, later_to = await _person(databases)
    async with databases.app.begin() as connection:
        await connection.execute(
            plan_reminders.insert().values(
                user_id=earlier_id,
                kind=ReminderKind.LAST_DAY,
                ends_on=TODAY,
                owed_at=NOW - timedelta(minutes=1),
                owed_on=TODAY,
                emailed_at=NOW - timedelta(minutes=1),
            )
        )
    await _owed(databases, later_id, ReminderKind.LAST_DAY)
    await _room_for_one_more(databases, monkeypatch)
    assert len(_to(await _send(databases, FakeEmailSender()), later_to)) == 1


async def test_an_approval_already_emailed_takes_no_room(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    earlier_id, _ = await _person(databases)
    later_id, later_to = await _person(databases)
    await _approved(databases, earlier_id, RequestState.APPROVED)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(payment_requests)
            .where(payment_requests.c.user_id == earlier_id)
            .values(decided_at=NOW - timedelta(minutes=1), approved_emailed_at=NOW)
        )
    await _approved(databases, later_id, RequestState.APPROVED)
    await _room_for_one_more(databases, monkeypatch)
    assert len(_to(await _send(databases, FakeEmailSender()), later_to)) == 1


async def test_a_renewal_since_the_round_read_stops_the_email(databases: Databases) -> None:
    user_id, _ = await _person(databases)
    await _owed(databases, user_id, ReminderKind.ENDS_SOON)
    await ask_for_a_renewal(databases, user_id, RequestState.PROOF_SENT, NOW)
    claim = plan_emails.ReminderClaim(user_id, ReminderKind.ENDS_SOON, TODAY, TODAY)
    assert not await plan_emails._is_claimed(databases.app, claim, NOW)  # pyright: ignore[reportPrivateUsage] -- the check right before a send


async def test_no_approval_email_to_someone_not_let_in(databases: Databases) -> None:
    user_id, address = await _person(databases)
    await _approved(databases, user_id, RequestState.APPROVED)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(approval_status=ApprovalStatus.DECLINED)
        )
    assert _to(await _send(databases, FakeEmailSender()), address) == []
