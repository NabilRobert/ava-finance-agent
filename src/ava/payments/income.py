"""What the plans brought in (D143): the approved payments, summed per month and as a CSV.

A month is the admin's (WIB), by the day of the approval. An undone payment isn't income: its
days were taken back, so it is in neither. One marked as returned stays in the CSV with the
day it was sent back, and leaves the sum of the month it was approved in.

Both answers are made from the same lines, so they can't disagree. The bank details are in
neither, and nothing here is ever logged. A code that still works is the person's own, so its
cell stays empty until the plan is switched on (bug 183); a deleted person's record keeps its
code, which no longer works.
"""

import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import kept_payments, payment_requests
from ava.content.tables import users
from ava.payments.admin_filters import NEWEST_VERSION, admins_day
from ava.payments.vocabulary import PAID_STATES, RequestState, is_code_live
from ava.people.shown_names import shown_name
from ava.plans.catalog import PlanName
from ava.spreadsheet_text import safe_for_spreadsheets

INCOME_FILE: Final = "pemasukan-paket.csv"
HEADER: Final = (
    "approved_on",
    "code",
    "tag",
    "yosan_username",
    "name",
    "telegram_username",
    "plan",
    "months",
    "amount",
    "currency",
    "returned_on",
    "deleted_on",
)


@dataclass(frozen=True)
class IncomeLine:
    """One approved payment."""

    approved_at: datetime
    code: str | None  # None while it still works: it is the person's own (bug 183)
    tag: str | None  # None: the account is deleted
    yosan_username: str | None  # None: none, or the agreement they accepted hides it
    display_name: str | None  # None: as for the username
    telegram_username: str | None  # None: as above, or the account is deleted
    plan: PlanName
    months: int
    amount_minor: int  # whole rupiah (D39)
    currency: str
    returned_at: datetime | None  # None: nothing sent back
    deleted_on: date | None  # when the account was deleted; None: it exists


@dataclass(frozen=True)
class MonthIncome:
    first_day: date  # of the month
    currency: str
    payments: int  # approved and not returned
    amount_minor: int
    returned_payments: int  # approved in this month too, and sent back at any time since
    returned_minor: int


async def income_lines(connection: AsyncConnection) -> list[IncomeLine]:
    """Every approved payment, oldest first, also of accounts deleted since (D145)."""
    lines = await _lines_of_people(connection) + await _lines_of_deleted(connection)
    return sorted(lines, key=lambda line: (line.approved_at, line.code or ""))


async def _lines_of_people(connection: AsyncConnection) -> list[IncomeLine]:
    rows = await connection.execute(
        select(
            payment_requests,
            users.c.yosan_username,
            users.c.display_name,
            users.c.username,
            NEWEST_VERSION.label("agreement_version"),
        )
        .join(users, users.c.user_id == payment_requests.c.user_id)
        .where(payment_requests.c.state.in_(PAID_STATES))
    )
    lines: list[IncomeLine] = []
    for row in rows:
        payer = shown_name(
            row.user_id,
            row.yosan_username,
            row.display_name,
            row.username,
            row.agreement_version,
        )
        lines.append(
            IncomeLine(
                approved_at=row.decided_at,  # the approval: switching on doesn't change it
                code=None if is_code_live(RequestState(row.state)) else row.code,
                tag=payer.tag,
                yosan_username=payer.yosan_username,
                display_name=payer.display_name,
                telegram_username=payer.telegram_username,
                plan=PlanName(row.plan),
                months=row.months,
                amount_minor=row.amount_minor,
                currency=row.currency,
                returned_at=row.returned_at,
                deleted_on=None,
            )
        )
    return lines


async def _lines_of_deleted(connection: AsyncConnection) -> list[IncomeLine]:
    """Their records hold a name only when the agreement said it stays (kept_payments.py)."""
    rows = await connection.execute(select(kept_payments))
    return [
        IncomeLine(
            approved_at=row.approved_at,
            code=row.code,
            tag=None,
            yosan_username=row.username,
            display_name=row.display_name,
            telegram_username=None,
            plan=PlanName(row.plan),
            months=row.months,
            amount_minor=row.amount_minor,
            currency=row.currency,
            returned_at=row.returned_at,
            deleted_on=row.deleted_on,
        )
        for row in rows
    ]


def income_by_month(lines: list[IncomeLine]) -> list[MonthIncome]:
    """Newest first; a month in which nothing was approved is left out."""
    in_month: defaultdict[tuple[date, str], list[IncomeLine]] = defaultdict(list)
    for line in lines:
        month = admins_day(line.approved_at).replace(day=1)
        in_month[month, line.currency].append(line)
    return [_month_of(key, in_month[key]) for key in sorted(in_month, reverse=True)]


def _month_of(key: tuple[date, str], lines: list[IncomeLine]) -> MonthIncome:
    first_day, currency = key
    stayed = [line.amount_minor for line in lines if line.returned_at is None]
    returned = [line.amount_minor for line in lines if line.returned_at is not None]
    return MonthIncome(first_day, currency, len(stayed), sum(stayed), len(returned), sum(returned))


def income_csv(lines: list[IncomeLine]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(HEADER)
    writer.writerows(_cells(line) for line in lines)
    return output.getvalue()


def _cells(line: IncomeLine) -> tuple[object, ...]:
    return (
        admins_day(line.approved_at),
        line.code or "",
        line.tag or "",
        safe_for_spreadsheets(line.yosan_username or ""),
        safe_for_spreadsheets(line.display_name or ""),
        safe_for_spreadsheets(line.telegram_username or ""),
        line.plan.value,
        line.months,
        line.amount_minor,
        line.currency,
        "" if line.returned_at is None else admins_day(line.returned_at),
        line.deleted_on or "",
    )
