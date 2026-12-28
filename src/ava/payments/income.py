"""What the plans brought in (D143): the approved payments, summed per month and as a CSV.

A month is the admin's (WIB), by the day of the approval. An undone payment isn't income: its
days were taken back, so it is in neither. One marked as returned stays in the CSV with the
day it was sent back, and leaves the sum of the month it was approved in.

Both answers are made from the same lines, so they can't disagree. The bank details are in
neither, and nothing here is ever logged.
"""

import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.content.tables import users
from ava.payments.admin_filters import NEWEST_VERSION, admins_day
from ava.payments.payer_names import shown_payer
from ava.payments.vocabulary import RequestState
from ava.plans.catalog import PlanName
from ava.spreadsheet_text import safe_for_spreadsheets

INCOME_FILE: Final = "pemasukan-paket.csv"
PAID_STATES: Final = (RequestState.APPROVED, RequestState.ACTIVE)
HEADER: Final = (
    "approved_on",
    "code",
    "tag",
    "username",
    "name",
    "plan",
    "months",
    "amount",
    "currency",
    "returned_on",
)


@dataclass(frozen=True)
class IncomeLine:
    """One approved payment."""

    approved_at: datetime
    code: str
    tag: str
    username: str | None  # None: none, or the agreement they accepted hides it
    display_name: str | None  # None: as for the username
    plan: PlanName
    months: int
    amount_minor: int  # whole rupiah (D39)
    currency: str
    returned_at: datetime | None  # None: nothing sent back


@dataclass(frozen=True)
class MonthIncome:
    first_day: date  # of the month
    currency: str
    payments: int  # approved and not returned
    amount_minor: int


async def income_lines(connection: AsyncConnection) -> list[IncomeLine]:
    """Every approved payment, oldest first; the caller keeps the few it needs in memory."""
    rows = await connection.execute(
        select(
            payment_requests,
            users.c.display_name,
            users.c.username,
            NEWEST_VERSION.label("agreement_version"),
        )
        .join(users, users.c.user_id == payment_requests.c.user_id)
        .where(payment_requests.c.state.in_(PAID_STATES))
        .order_by(payment_requests.c.decided_at, payment_requests.c.request_id)
    )
    lines: list[IncomeLine] = []
    for row in rows:
        payer = shown_payer(row.user_id, row.display_name, row.username, row.agreement_version)
        lines.append(
            IncomeLine(
                approved_at=row.decided_at,  # the approval: switching on doesn't change it
                code=row.code,
                tag=payer.tag,
                username=payer.username,
                display_name=payer.display_name,
                plan=PlanName(row.plan),
                months=row.months,
                amount_minor=row.amount_minor,
                currency=row.currency,
                returned_at=row.returned_at,
            )
        )
    return lines


def income_by_month(lines: list[IncomeLine]) -> list[MonthIncome]:
    """Newest first; a month in which nothing was kept is left out."""
    kept: defaultdict[tuple[date, str], list[int]] = defaultdict(list)
    for line in lines:
        if line.returned_at is None:
            month = admins_day(line.approved_at).replace(day=1)
            kept[month, line.currency].append(line.amount_minor)
    return [
        MonthIncome(month, currency, len(amounts), sum(amounts))
        for (month, currency), amounts in sorted(kept.items(), reverse=True)
    ]


def income_csv(lines: list[IncomeLine]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(HEADER)
    writer.writerows(_cells(line) for line in lines)
    return output.getvalue()


def _cells(line: IncomeLine) -> tuple[object, ...]:
    return (
        admins_day(line.approved_at),
        line.code,
        line.tag,
        safe_for_spreadsheets(line.username or ""),
        safe_for_spreadsheets(line.display_name or ""),
        line.plan.value,
        line.months,
        line.amount_minor,
        line.currency,
        "" if line.returned_at is None else admins_day(line.returned_at),
    )
