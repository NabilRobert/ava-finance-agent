"""The admin's Pembayaran lists (D132): who waits for Setujui, whose plan ends this week,
and everything else.

Names follow the people list's rule (people/people_list.py): only for someone whose
accepted agreement says the admin sees them (D48). The search follows it too, or finding a
hidden name would give it away. Someone who asked to be deleted is in no list.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final, Literal
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, String, and_, cast, exists, false, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity.overview import TAG_LENGTH
from ava.agreement import NAMES_SHOWN_FROM_VERSION
from ava.content.agreement_tables import agreement_acceptances
from ava.content.payment_tables import payment_requests
from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.metadata.vocabulary import OwnerKind
from ava.payments.periods import Standing, first_day_from, last_day_after, last_paid_day
from ava.payments.proofs import ProofShown, proofs_of
from ava.payments.requests import PlanRequest, request_from, requests_with_days, settle_started
from ava.payments.vocabulary import UNPAID_STATES, RequestState
from ava.people.approvals import DEFAULT_TIME_ZONE
from ava.plans.catalog import PlanName
from ava.plans.plan_on import plan_on
from ava.request.gates import not_pending

# Menunggu, Berakhir minggu ini and Riwayat.
type PaymentView = Literal["waiting", "ending", "history"]
# Where Yosan can answer the person: Telegram at once, WhatsApp with their next message.
type PaymentChannel = Literal["telegram", "whatsapp", "web"]

PAGE_SIZE: Final = 50
ENDING_WITHIN: Final = timedelta(days=7)
_LATER = paid_periods.alias("later_periods")

_NEWEST_VERSION = (
    select(func.coalesce(func.max(agreement_acceptances.c.version), 0))
    .where(agreement_acceptances.c.user_id == payment_requests.c.user_id)
    .scalar_subquery()
)
_HAS_WHATSAPP = exists().where(whatsapp_accounts.c.user_id == payment_requests.c.user_id)


@dataclass(frozen=True)
class PaymentItem:
    """One request in the admin's list, and who made it."""

    request: PlanRequest
    tag: str  # the short tag Proses Yosan shows
    display_name: str | None  # None when the agreement they accepted hides it, or they have none
    username: str | None  # None when hidden, or their Telegram has no @name
    channel: PaymentChannel
    plan_now: PlanName | None  # None while plans are off
    proofs: list[ProofShown]
    ends_on_if_approved: date | None  # its last day if approved now; None once it can't be


@dataclass(frozen=True)
class PaymentPage:
    items: list[PaymentItem]
    next: uuid.UUID | None  # the last item's id, to ask for older ones; None at the end


@dataclass(frozen=True)
class PaymentQuery:
    view: PaymentView
    search: str = ""  # a code, a name, an @username or a tag; empty lists everyone
    before: uuid.UUID | None = None  # the last request already seen; None starts at the newest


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
            .add_columns(
                users.c.display_name,
                users.c.username,
                users.c.time_zone,
                last_paid_day(payment_requests.c.user_id).label("paid_until"),
                users.c.telegram_user_id.is_not(None).label("has_telegram"),
                _HAS_WHATSAPP.label("has_whatsapp"),
                _NEWEST_VERSION.label("agreement_version"),
            )
            .where(
                not_pending(OwnerKind.USER, payment_requests.c.user_id),
                *_in_view(query.view, now),
                *_matching(query.search),
                *_older_than(query.before),
            )
            .order_by(*newest_first)
            .limit(PAGE_SIZE + 1)  # one more says whether there is a next page
        )
    ).all()
    shown = rows[:PAGE_SIZE]
    proofs = await proofs_of(connection, [row.request_id for row in shown])
    items: list[PaymentItem] = []
    for row in shown:
        is_named = row.agreement_version >= NAMES_SHOWN_FROM_VERSION
        plan = await plan_on(connection, row.user_id, now, starts_on)
        request = request_from(row)
        today = now.astimezone(ZoneInfo(row.time_zone or DEFAULT_TIME_ZONE)).date()
        items.append(
            PaymentItem(
                request=request,
                tag=row.user_id.hex[:TAG_LENGTH],
                display_name=row.display_name if is_named else None,
                username=row.username if is_named else None,
                channel=_channel(row.has_telegram, row.has_whatsapp),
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


def _channel(has_telegram: bool, has_whatsapp: bool) -> PaymentChannel:
    if has_telegram:
        return "telegram"
    return "whatsapp" if has_whatsapp else "web"


def _in_view(view: PaymentView, now: datetime) -> list[ColumnElement[bool]]:
    if view == "waiting":
        return [payment_requests.c.state == RequestState.PROOF_SENT]
    if view == "history":  # a sign-up with no proof too: its payer may write to the admin
        return [payment_requests.c.state != RequestState.PROOF_SENT]
    # The admin's own week: a day's difference in the person's zone doesn't matter here.
    today = now.astimezone(ZoneInfo(DEFAULT_TIME_ZONE)).date()
    has_later_days = exists().where(
        _LATER.c.user_id == paid_periods.c.user_id, _LATER.c.last_day > paid_periods.c.last_day
    )
    return [
        payment_requests.c.state == RequestState.ACTIVE,
        paid_periods.c.last_day.between(today, today + ENDING_WITHIN),
        ~has_later_days,  # renewed already
    ]


def _matching(search: str) -> list[ColumnElement[bool]]:
    typed = search.strip().removeprefix("@")
    if not typed:
        return []
    is_named = _NEWEST_VERSION >= NAMES_SHOWN_FROM_VERSION
    name_matches = or_(
        users.c.display_name.icontains(typed, autoescape=True),
        users.c.username.icontains(typed, autoescape=True),
    )
    tag = func.left(cast(payment_requests.c.user_id, String), TAG_LENGTH)
    return [
        or_(
            payment_requests.c.code == typed,
            tag == typed.lower(),
            and_(is_named, func.coalesce(name_matches, false())),
        )
    ]


def _older_than(before: uuid.UUID | None) -> list[ColumnElement[bool]]:
    if before is None:
        return []
    seen = payment_requests.alias("seen_request")
    last_seen = (
        select(seen.c.created_at, seen.c.request_id)
        .where(seen.c.request_id == before)
        .scalar_subquery()
    )
    return [tuple_(payment_requests.c.created_at, payment_requests.c.request_id) < last_seen]
