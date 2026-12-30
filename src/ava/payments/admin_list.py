"""The admin's Pembayaran list (D132): who waits for Setujui, and every request there is,
narrowed by what the admin chose (admin_filters.py).

Names follow the shared rule (people/shown_names.py): only for someone whose accepted
agreement says the admin sees them (D48, D144). The search follows it too, or finding a
hidden name would give it away. Someone who asked to be deleted is in no list.
"""

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Final
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.contact_tables import contact_numbers
from ava.content.payment_tables import payment_requests
from ava.content.tables import users
from ava.metadata.vocabulary import OwnerKind
from ava.payments.admin_filters import (
    CHANNEL,
    NEWEST_VERSION,
    PaymentChannel,
    PaymentQuery,
    PaymentStanding,
    admins_day,
    conditions,
    standing_on,
)
from ava.payments.periods import Standing, first_day_from, last_day_after, last_paid_day
from ava.payments.proofs import ProofShown, proofs_of
from ava.payments.requests import PlanRequest, request_from, requests_with_days, settle_started
from ava.payments.vocabulary import UNPAID_STATES
from ava.people.default_zone import DEFAULT_TIME_ZONE
from ava.people.shown_names import ShownName, shown_name
from ava.plans.catalog import PlanName
from ava.plans.plan_on import plan_on
from ava.request.gates import not_pending

PAGE_SIZE: Final = 50


@dataclass(frozen=True)
class PaymentItem:
    """One request in the admin's list, and who made it."""

    request: PlanRequest
    payer: ShownName
    contact_number: str | None = field(repr=False)  # None: none given (D153)
    channel: PaymentChannel
    standing: PaymentStanding | None  # None unless the request's state is active
    plan_now: PlanName | None  # None while plans are off
    proofs: list[ProofShown]
    ends_on_if_approved: date | None  # its last day if approved now; None once it can't be


@dataclass(frozen=True)
class PaymentPage:
    items: list[PaymentItem]
    next: uuid.UUID | None  # the last item's id, to ask for older ones; None at the end


async def list_payments(
    connection: AsyncConnection, query: PaymentQuery, now: datetime, starts_on: date | None
) -> PaymentPage:
    """One page, newest first."""
    await settle_started(connection, now)
    newest_first = (payment_requests.c.created_at.desc(), payment_requests.c.request_id.desc())
    rows = (
        await connection.execute(
            requests_with_days()
            .join(users, users.c.user_id == payment_requests.c.user_id)
            .outerjoin(contact_numbers, contact_numbers.c.user_id == users.c.user_id)
            .add_columns(
                users.c.yosan_username,
                users.c.display_name,
                users.c.username,
                users.c.time_zone,
                contact_numbers.c.number.label("contact_number"),
                last_paid_day(payment_requests.c.user_id).label("paid_until"),
                CHANNEL.label("channel"),
                standing_on(admins_day(now)).label("standing"),
                NEWEST_VERSION.label("agreement_version"),
            )
            .where(
                not_pending(OwnerKind.USER, payment_requests.c.user_id),
                *conditions(query, now),
            )
            .order_by(*newest_first)
            .limit(PAGE_SIZE + 1)  # one more says whether there is a next page
        )
    ).all()
    shown = rows[:PAGE_SIZE]
    proofs = await proofs_of(connection, [row.request_id for row in shown])
    items: list[PaymentItem] = []
    for row in shown:
        payer = shown_name(
            row.user_id,
            row.yosan_username,
            row.display_name,
            row.username,
            row.agreement_version,
        )
        plan = await plan_on(connection, row.user_id, now, starts_on)
        request = request_from(row)
        today = now.astimezone(ZoneInfo(row.time_zone or DEFAULT_TIME_ZONE)).date()
        items.append(
            PaymentItem(
                request=request,
                payer=payer,
                contact_number=row.contact_number,
                channel=row.channel,
                standing=row.standing,
                plan_now=None if plan is None else plan.plan,
                proofs=proofs.get(row.request_id, []),
                ends_on_if_approved=_end_if_approved(
                    request, Standing(plan, row.paid_until, today)
                ),
            )
        )
    return PaymentPage(items, items[-1].request.request_id if len(rows) > PAGE_SIZE else None)


def _end_if_approved(request: PlanRequest, standing: Standing) -> date | None:
    """By the function the approval itself uses, so the confirm can't promise another day."""
    if request.state not in UNPAID_STATES:
        return None
    return last_day_after(first_day_from(standing, standing.today), request.months)
