"""What narrows the admin's Pembayaran list (D132): a view, a status, a moment, a channel and
a search. Each is a condition in the list's one query, so a page is always full and the next
one follows on.

The channel and the standing are worked out here in SQL, for the filter and for what each
item says, so the two can't disagree. "Today" is the admin's own day: a day's difference in
the person's zone doesn't matter here.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final, Literal, assert_never
from zoneinfo import ZoneInfo

from sqlalchemy import (
    ColumnElement,
    String,
    and_,
    case,
    cast,
    exists,
    extract,
    false,
    func,
    null,
    or_,
    select,
    tuple_,
)

from ava.activity.overview import TAG_LENGTH
from ava.agreement import NAMES_SHOWN_FROM_VERSION, USERNAMES_SHOWN_FROM_VERSION
from ava.content.agreement_tables import agreement_acceptances
from ava.content.payment_tables import payment_requests
from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.payments.vocabulary import RequestState
from ava.people.default_zone import DEFAULT_TIME_ZONE

type PaymentView = Literal["waiting", "all"]  # Menunggu and Semua
type PaymentStatus = Literal[
    "active", "inactive", "waiting_payment", "proof_sent", "rejected", "approved"
]
type PaymentWhen = Literal["begun", "ends_week", "ends_month"]
# Where Yosan can answer the person: Telegram at once, WhatsApp with their next message.
type PaymentChannel = Literal["telegram", "whatsapp", "web"]
# How a request that is on stands today: its paid days cover it, are still to come (a renewal
# bought early), or are over.
type PaymentStanding = Literal["active", "upcoming", "ended"]

ENDING_WITHIN: Final = timedelta(days=7)
BEGUN_WITHIN: Final = timedelta(days=6)  # before today, so a week with today in it
_LATER = paid_periods.alias("later_periods")

NEWEST_VERSION: Final = (
    select(func.coalesce(func.max(agreement_acceptances.c.version), 0))
    .where(agreement_acceptances.c.user_id == payment_requests.c.user_id)
    .scalar_subquery()
)
CHANNEL: Final = case(
    (users.c.telegram_user_id.is_not(None), "telegram"),
    (exists().where(whatsapp_accounts.c.user_id == payment_requests.c.user_id), "whatsapp"),
    else_="web",
)
_IS_ON: Final = payment_requests.c.state == RequestState.ACTIVE
_HAS_LATER_DAYS: Final = exists().where(
    _LATER.c.user_id == paid_periods.c.user_id, _LATER.c.last_day > paid_periods.c.last_day
)


@dataclass(frozen=True)
class PaymentQuery:
    """What the admin chose. Everything chosen must hold."""

    view: PaymentView
    search: str = ""  # a code, a name, an @username or a tag; empty lists everyone
    before: uuid.UUID | None = None  # the last request already seen; None starts at the newest
    status: PaymentStatus | None = None  # None: every status
    when: PaymentWhen | None = None  # None: any time
    channel: PaymentChannel | None = None  # None: every channel


def admins_day(now: datetime) -> date:
    return now.astimezone(ZoneInfo(DEFAULT_TIME_ZONE)).date()


def standing_on(today: date) -> ColumnElement[str | None]:
    """The request's PaymentStanding; null unless its state is active."""
    return case(
        (~_IS_ON, null()),
        (paid_periods.c.first_day > today, "upcoming"),
        (paid_periods.c.last_day < today, "ended"),
        (paid_periods.c.last_day >= today, "active"),
    )


def conditions(query: PaymentQuery, now: datetime) -> list[ColumnElement[bool]]:
    today = admins_day(now)
    chosen = [*_in_view(query.view), *_matching(query.search), *older_than(query.before)]
    if query.status is not None:
        chosen.append(_with_status(query.status, today))
    if query.when is not None:  # on: approved days begin on the person's day, not the admin's
        chosen += [_IS_ON, *_at(query.when, today)]
    if query.channel is not None:
        chosen.append(CHANNEL == query.channel)
    return chosen


def _in_view(view: PaymentView) -> list[ColumnElement[bool]]:
    match view:
        case "all":
            return []
        case "waiting":
            return [payment_requests.c.state == RequestState.PROOF_SENT]
        case _:
            assert_never(view)


def _with_status(status: PaymentStatus, today: date) -> ColumnElement[bool]:
    if status == "active":
        return standing_on(today) == "active"
    if status == "inactive":  # closed, or over and not renewed
        return or_(
            payment_requests.c.state.in_((RequestState.CANCELLED, RequestState.UNDONE)),
            and_(standing_on(today) == "ended", ~_HAS_LATER_DAYS),
        )
    return payment_requests.c.state == RequestState(status)


def _at(when: PaymentWhen, today: date) -> list[ColumnElement[bool]]:
    match when:
        case "begun":
            return [paid_periods.c.first_day.between(today - BEGUN_WITHIN, today)]
        case "ends_week":
            return [
                paid_periods.c.last_day.between(today, today + ENDING_WITHIN),
                ~_HAS_LATER_DAYS,  # renewed already
            ]
        case "ends_month":
            return [
                extract("year", paid_periods.c.last_day) == today.year,
                extract("month", paid_periods.c.last_day) == today.month,
                ~_HAS_LATER_DAYS,
            ]
        case _:
            assert_never(when)


def _matching(search: str) -> list[ColumnElement[bool]]:
    """A name is found only when it is shown (people/shown_names.py), or finding it would give
    it away."""
    typed = search.strip().removeprefix("@")
    if not typed:
        return []
    telegram_matches = or_(
        users.c.display_name.icontains(typed, autoescape=True),
        users.c.username.icontains(typed, autoescape=True),
    )
    yosan_matches = users.c.yosan_username.icontains(typed, autoescape=True)
    tag = func.left(cast(payment_requests.c.user_id, String), TAG_LENGTH)
    return [
        or_(
            payment_requests.c.code == typed,
            tag == typed.lower(),
            and_(
                NEWEST_VERSION >= NAMES_SHOWN_FROM_VERSION, func.coalesce(telegram_matches, false())
            ),
            and_(
                NEWEST_VERSION >= USERNAMES_SHOWN_FROM_VERSION,
                func.coalesce(yosan_matches, false()),
            ),
        )
    ]


def older_than(before: uuid.UUID | None) -> list[ColumnElement[bool]]:
    """Newest first, what comes after `before`; None: everything."""
    if before is None:
        return []
    seen = payment_requests.alias("seen_request")
    last_seen = (
        select(seen.c.created_at, seen.c.request_id)
        .where(seen.c.request_id == before)
        .scalar_subquery()
    )
    return [tuple_(payment_requests.c.created_at, payment_requests.c.request_id) < last_seen]
