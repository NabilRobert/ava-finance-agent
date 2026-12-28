"""Records of payments that outlive the account (D145): the operator has to be able to show
what came in after a person has gone.

When a person is really deleted, each payment that was approved and not undone leaves one row
in `kept_payments`, in the transaction that removes the payment itself. A deletion cancelled
in its grace period therefore leaves nothing. The row has no link to a person: someone who
signs up again isn't connected to it. The proofs and everything else still go.

The username and the name are kept only for someone who accepted the agreement that says so
(`name_stays`). The admin's Block asks the same, as it clears a name a week before the
deletion comes (people/approvals.py).
"""

import uuid
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import ColumnElement, Date, and_, case, delete, exists, literal, null, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.agreement_tables import agreement_acceptances
from ava.content.payment_tables import kept_payments, payment_requests
from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.limits.budget import BUDGET_ZONE
from ava.payments.vocabulary import PAID_STATES

NAMES_KEPT_FROM_VERSION: Final = 11  # the first agreement that says a payment's record stays
RECORD_RETENTION: Final = timedelta(days=3653)  # ten years from the approval, leap days too
_PAID = payment_requests.alias("paid_requests")  # so a query on the requests can ask too


def leaves_records(user_id: object) -> ColumnElement[bool]:
    """True when deleting this person leaves a record: they have an approved payment that
    wasn't undone."""
    return exists().where(_PAID.c.user_id == user_id, _PAID.c.state.in_(PAID_STATES))


def name_stays(user_id: object) -> ColumnElement[bool]:
    """True when their records will hold the name too."""
    has_agreed = exists().where(
        agreement_acceptances.c.user_id == user_id,
        agreement_acceptances.c.version >= NAMES_KEPT_FROM_VERSION,
    )
    return and_(leaves_records(user_id), has_agreed)


async def keep_payments_of(connection: AsyncConnection, user_id: uuid.UUID, now: datetime) -> None:
    """Copies the person's approved payments before they are deleted. A deletion done again
    after a restored backup finds the record there and adds nothing."""
    may_keep_name = name_stays(users.c.user_id)
    payments = (
        select(
            payment_requests.c.request_id,
            payment_requests.c.decided_at,  # the approval: switching on doesn't change it
            payment_requests.c.code,
            payment_requests.c.plan,
            payment_requests.c.months,
            payment_requests.c.amount_minor,
            payment_requests.c.currency,
            payment_requests.c.returned_at,
            paid_periods.c.first_day,
            paid_periods.c.last_day,
            case((may_keep_name, users.c.yosan_username), else_=null()),
            case((may_keep_name, users.c.display_name), else_=null()),
            literal(now.astimezone(BUDGET_ZONE).date(), Date),
        )
        .join(users, users.c.user_id == payment_requests.c.user_id)
        .outerjoin(paid_periods, paid_periods.c.period_id == payment_requests.c.period_id)
        .where(payment_requests.c.user_id == user_id, payment_requests.c.state.in_(PAID_STATES))
    )
    await connection.execute(
        insert(kept_payments)
        .from_select(
            [
                "request_id",
                "approved_at",
                "code",
                "plan",
                "months",
                "amount_minor",
                "currency",
                "returned_at",
                "first_day",
                "last_day",
                "username",
                "display_name",
                "deleted_on",
            ],
            payments,
        )
        .on_conflict_do_nothing(index_elements=["request_id"])
    )


async def forget_old_records(connection: AsyncConnection, now: datetime) -> int:
    """How many records it removed: those approved more than ten years ago."""
    removed = await connection.execute(
        delete(kept_payments).where(kept_payments.c.approved_at < now - RECORD_RETENTION)
    )
    return removed.rowcount
