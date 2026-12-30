"""Whether an approval opens a frozen account (src/ava/plans/plan_starts.py:
opens_a_frozen_account, D160): it does when this try began on or after the first frozen day.
A try begins with its earliest proof since the last decision, or with the approval itself.
Then it says "active again" at once; otherwise the plan's start is told when its days begin."""

import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select

from ava.content.payment_tables import payment_proofs, payment_requests
from ava.content.reminder_tables import plan_reminders
from ava.payments.decisions import approve
from ava.payments.vocabulary import RequestState
from ava.plans.plan_starts import write_plan_starts
from ava.plans.reminder_kinds import PLAN_STARTS, ReminderKind

from ...conftest import Databases
from ...support.plans import person_who_joined

STARTS_ON = date(2027, 2, 1)
JOINED_BEFORE = datetime(2027, 1, 10, tzinfo=UTC)  # free to 28 February, frozen from 4 March
WIB = ZoneInfo("Asia/Jakarta")
APPROVED_ON = date(2027, 3, 10)  # its days begin by themselves on 13 March, to 12 April
LAST_DAY = date(2027, 4, 12)
OPENED = [(ReminderKind.ACTIVE_AGAIN, LAST_DAY)]


def _at(day: date, hour: int = 9) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=WIB).astimezone(UTC)


async def _approved(
    databases: Databases,
    proofs_on: list[datetime],
    state: RequestState = RequestState.PROOF_SENT,
    decided_at: datetime | None = None,  # an earlier decision, such as a rejection
) -> uuid.UUID:
    """A frozen person's request with those proofs, approved on APPROVED_ON; the person."""
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    request_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            payment_requests.insert().values(
                request_id=request_id,
                user_id=user_id,
                plan="pribadi",
                months=1,
                amount_minor=40_000,
                currency="IDR",
                state=state,
                created_at=min([*proofs_on, _at(APPROVED_ON)]),
                decided_at=decided_at,
            )
        )
        for sent_at in proofs_on:
            await connection.execute(
                payment_proofs.insert().values(
                    proof_id=uuid.uuid4(),
                    request_id=request_id,
                    media_type="image/jpeg",
                    size_bytes=1,
                    sent_hash=uuid.uuid4().hex,
                    created_at=sent_at,
                )
            )
    async with databases.app.begin() as connection:
        await approve(connection, request_id, _at(APPROVED_ON), STARTS_ON)
    return user_id


async def _told(databases: Databases, user_id: uuid.UUID) -> list[tuple[ReminderKind, date]]:
    async with databases.app.connect() as connection:
        rows = await connection.execute(
            select(plan_reminders.c.kind, plan_reminders.c.ends_on).where(
                plan_reminders.c.user_id == user_id, plan_reminders.c.kind.in_(PLAN_STARTS)
            )
        )
    return [(row.kind, row.ends_on) for row in rows]


async def _days_begin(databases: Databases) -> None:
    async with databases.app.begin() as connection:
        await write_plan_starts(connection, _at(date(2027, 3, 13)), STARTS_ON)


async def test_a_first_proof_sent_while_frozen_opens_it(databases: Databases) -> None:
    user_id = await _approved(databases, [_at(date(2027, 3, 8))])
    assert await _told(databases, user_id) == OPENED


async def test_a_proof_sent_on_the_first_frozen_day_opens_it(databases: Databases) -> None:
    user_id = await _approved(databases, [_at(date(2027, 3, 4), 0)])  # just past midnight
    assert await _told(databases, user_id) == OPENED


async def test_a_proof_from_the_extra_days_says_the_plan_began_when_it_does(
    databases: Databases,
) -> None:
    """Bug 280: the proof held the freeze off, so nothing was frozen to open again."""
    user_id = await _approved(databases, [_at(date(2027, 3, 2))])
    assert await _told(databases, user_id) == []
    await _days_begin(databases)
    assert await _told(databases, user_id) == [(ReminderKind.PLAN_STARTED, LAST_DAY)]


async def test_a_second_photo_of_the_same_try_after_the_freeze_day_changes_nothing(
    databases: Databases,
) -> None:
    user_id = await _approved(databases, [_at(date(2027, 3, 3)), _at(date(2027, 3, 5))])
    assert await _told(databases, user_id) == []


async def test_a_new_proof_after_a_turn_down_while_frozen_opens_it(databases: Databases) -> None:
    """Bug 288: the first proof came in the extra days, was turned down once frozen."""
    proofs = [_at(date(2027, 3, 2)), _at(date(2027, 3, 8))]
    user_id = await _approved(databases, proofs, decided_at=_at(date(2027, 3, 6)))
    assert await _told(databases, user_id) == OPENED


async def test_an_approval_after_a_turn_down_with_no_new_proof_opens_it(
    databases: Databases,
) -> None:
    """Bug 288: turned down by mistake once frozen, approved later after all."""
    user_id = await _approved(
        databases, [_at(date(2027, 3, 2))], RequestState.REJECTED, _at(date(2027, 3, 6))
    )
    assert await _told(databases, user_id) == OPENED
