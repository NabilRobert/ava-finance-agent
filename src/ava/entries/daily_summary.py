"""The daily summary (D42): each person's day in numbers, at the time they chose.

The bot asks every minute which summaries are due (`due_summaries`), sends each one as a
fixed template in the person's language, and marks it sent (`mark_sent`). No model is
involved: the numbers come straight from the person's own entries, so it costs no tokens.
At most DUE_PER_REQUEST come back per request, and the bot asks again until nothing new
is left, so the 00:01 rush never makes one request outlast the bot's 60 s timeout.

A time before noon covers the day before ("00:01" sums up the day that just ended); a
time from noon on covers the day so far. Only the latest day is ever sent, so a bot that
was down for a while sends no backlog. Personal entries only: business ledgers aren't
summed here.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from typing import TypedDict
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Row, and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.acceptance import has_accepted
from ava.content.tables import ledger_entries, users
from ava.database.owner_scope import owner_for, scope_to
from ava.metadata.vocabulary import ApprovalStatus, EntryDirection, OwnerKind
from ava.offered_languages import handed_out_language
from ava.people.freezing import not_frozen
from ava.plans.plan_on import is_frozen_for_not_paying
from ava.request.gates import not_pending

NOON = time(12)
TOP_CATEGORIES = 3
# About 0.4 s of work with the ledger's owner index (2,000 summaries measured 3.7 s, the
# 2.2 capacity check): far inside the bot's 60 s timeout, and few rounds at 00:01.
DUE_PER_REQUEST = 200


@dataclass(frozen=True)
class SummarySettings:
    is_enabled: bool
    at: time


class CurrencyTotal(TypedDict):
    """One currency's sums for the day, never mixed with another's (D39)."""

    currency: str
    spent_minor: int
    income_minor: int


class TopSpending(TypedDict):
    """One of the day's biggest spending categories, in one currency."""

    category: str
    currency: str
    amount_minor: int


class DaySummaryJson(TypedDict):
    """A day's summary as the routes send it."""

    user_id: str
    telegram_user_id: int | None  # None for someone on WhatsApp alone (W6)
    language: str | None  # None: no language known; the front end uses English
    day: str  # "2026-12-06"
    is_today: bool  # a time from noon on: the day so far
    entry_count: int
    totals: list[CurrencyTotal]
    top_spending: list[TopSpending]


@dataclass(frozen=True)
class DaySummary:
    """One person's day: totals per currency (never mixed, D39) and the biggest spending."""

    user_id: uuid.UUID
    telegram_user_id: int | None  # None for someone on WhatsApp alone (W6)
    language: str | None  # None: no language known; the front end uses English
    day: date
    is_today: bool  # a time from noon on: the day so far
    entry_count: int
    totals: list[CurrencyTotal]
    top_spending: list[TopSpending]

    def as_json(self) -> DaySummaryJson:
        return {
            "user_id": str(self.user_id),
            "telegram_user_id": self.telegram_user_id,
            "language": self.language,
            "day": self.day.isoformat(),
            "is_today": self.is_today,
            "entry_count": self.entry_count,
            "totals": self.totals,
            "top_spending": self.top_spending,
        }


# Any row a select returns, whatever its columns: ava/whatsapp/people.py reads its own.
type AnyRow = Row[*tuple[object, ...]]


@dataclass(frozen=True)
class SummaryPerson:
    """Who a summary is for, from the `users` row its caller read."""

    user_id: uuid.UUID
    telegram_user_id: int | None  # None for someone on WhatsApp alone (W6)
    language: str | None  # None: no language known; the front end uses English
    summary_time: time  # when it's sent; from noon on it covers the day so far

    @classmethod
    def of(cls, row: AnyRow) -> "SummaryPerson":
        """The four columns of a row that selected them (and maybe more)."""
        return cls(row.user_id, row.telegram_user_id, row.language, row.summary_time)


class SettingsChanges(TypedDict, total=False):
    """The `users` columns a settings change writes; a field left out stays as it is."""

    summary_enabled: bool
    summary_time: time


def covered_day(local_now: datetime, at: time) -> date | None:
    """The day a summary sent at `at` covers, once that time has come today; None before."""
    if local_now.time() < at:
        return None
    today = local_now.date()
    return today if at >= NOON else today - timedelta(days=1)


async def due_summaries(
    connection: AsyncConnection,
    now: datetime,
    limit: int = DUE_PER_REQUEST,
    *,
    starts_on: date | None,
) -> list[DaySummary]:
    """Up to `limit` of those whose time has come and whose latest day hasn't been summed up
    yet, in the same order every time, so the ones not yet marked sent come first again.
    `starts_on` is the plans' start (AVA_PLANS_START_ON); None: plans off."""
    people = await connection.execute(
        select(
            users.c.user_id,
            users.c.telegram_user_id,
            handed_out_language(),
            users.c.time_zone,
            users.c.summary_time,
            users.c.summary_sent_for,
        )
        .where(
            users.c.approval_status == ApprovalStatus.APPROVED,
            users.c.summary_enabled,
            users.c.telegram_user_id.is_not(None),
            not_pending(OwnerKind.USER, users.c.user_id),  # nothing during the grace period
            not_frozen(users.c.user_id),  # nor while frozen (D102)
        )
        .order_by(users.c.user_id)
    )
    due: list[DaySummary] = []
    for person in people.all():
        day = covered_day(now.astimezone(ZoneInfo(person.time_zone)), person.summary_time)
        if day is None or (person.summary_sent_for is not None and day <= person.summary_sent_for):
            continue
        if not await has_accepted(connection, person.user_id):  # nothing is read before (D35)
            continue
        if await is_frozen_for_not_paying(connection, person.user_id, now, starts_on):
            continue
        due.append(await summary_of(connection, SummaryPerson.of(person), day))
        if len(due) == limit:
            break
    return due


async def preview_summary(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> DaySummary:
    """Today so far, in the summary's own shape: the Account page's preview. The caller has
    already checked the person may read (approved, agreement accepted)."""
    person = (
        await connection.execute(
            select(
                users.c.user_id,
                users.c.telegram_user_id,
                handed_out_language(),
                users.c.time_zone,
                users.c.summary_time,
            ).where(users.c.user_id == user_id)
        )
    ).one()
    today = now.astimezone(ZoneInfo(person.time_zone)).date()
    return replace(await summary_of(connection, SummaryPerson.of(person), today), is_today=True)


async def summary_of(
    connection: AsyncConnection, person: SummaryPerson | AnyRow, day: date
) -> DaySummary:
    # A row is still what ava/whatsapp/people.py passes, until its own types land (A5).
    if not isinstance(person, SummaryPerson):
        person = SummaryPerson.of(person)
    await scope_to(connection, owner_for(person.user_id, None))
    # A business's entries carry no user id (confirm.py), so this is personal entries only.
    persons_entries_that_day = and_(
        ledger_entries.c.user_id == person.user_id, ledger_entries.c.occurred_on == day
    )
    return DaySummary(
        person.user_id,
        person.telegram_user_id,
        person.language,
        day,
        person.summary_time >= NOON,
        await connection.scalar(select(func.count()).where(persons_entries_that_day)) or 0,
        await _totals(connection, persons_entries_that_day),
        await _top_spending(connection, persons_entries_that_day),
    )


async def _totals(
    connection: AsyncConnection, that_day: ColumnElement[bool]
) -> list[CurrencyTotal]:
    rows = await connection.execute(
        select(
            ledger_entries.c.currency,
            ledger_entries.c.direction,
            func.sum(ledger_entries.c.amount_minor),
        )
        .where(that_day)
        .group_by(ledger_entries.c.currency, ledger_entries.c.direction)
        .order_by(ledger_entries.c.currency)
    )
    by_currency: dict[str, CurrencyTotal] = {}
    for currency, direction, total in rows.all():
        sums = by_currency.setdefault(
            currency, {"currency": currency, "spent_minor": 0, "income_minor": 0}
        )
        if direction == EntryDirection.INCOME:
            sums["income_minor"] = int(total)
        else:
            sums["spent_minor"] = int(total)
    return list(by_currency.values())


async def _top_spending(
    connection: AsyncConnection, that_day: ColumnElement[bool]
) -> list[TopSpending]:
    total = func.sum(ledger_entries.c.amount_minor).label("total")
    rows = await connection.execute(
        select(ledger_entries.c.category, ledger_entries.c.currency, total)
        .where(
            that_day,
            ledger_entries.c.direction == EntryDirection.SPENDING,
            ledger_entries.c.category.is_not(None),
        )
        .group_by(ledger_entries.c.category, ledger_entries.c.currency)
        .order_by(total.desc(), ledger_entries.c.category)
        .limit(TOP_CATEGORIES)
    )
    return [
        {"category": category, "currency": currency, "amount_minor": int(amount)}
        for category, currency, amount in rows.all()
    ]


async def mark_sent(connection: AsyncConnection, user_id: uuid.UUID, day: date) -> bool:
    """False when there is no such person."""
    marked = await connection.execute(
        update(users).where(users.c.user_id == user_id).values(summary_sent_for=day)
    )
    return marked.rowcount > 0


async def summary_settings(
    connection: AsyncConnection, user_id: uuid.UUID
) -> SummarySettings | None:
    row = (
        await connection.execute(
            select(users.c.summary_enabled, users.c.summary_time).where(users.c.user_id == user_id)
        )
    ).first()
    return None if row is None else SummarySettings(row.summary_enabled, row.summary_time)


async def change_summary_settings(
    connection: AsyncConnection, user_id: uuid.UUID, is_enabled: bool | None, at: time | None
) -> SummarySettings | None:
    """Changes what was given; None when there is no such person."""
    changes: SettingsChanges = {}
    if is_enabled is not None:
        changes["summary_enabled"] = is_enabled
    if at is not None:
        changes["summary_time"] = at.replace(second=0, microsecond=0)
    if changes:
        await connection.execute(update(users).where(users.c.user_id == user_id).values(**changes))
    return await summary_settings(connection, user_id)
