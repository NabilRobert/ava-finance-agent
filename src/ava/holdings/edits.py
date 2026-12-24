"""Changing a saved holding from the web's drawer (slice A3, AS6, AS8): its details, a
mistyped amount row, deleting a row, and closing it.

Only the owner's own: every statement is filtered by the owner, and row-level security
(the gates scope the transaction) backs the filter, so another person's id finds nothing,
as with entries (src/ava/entries/changes.py). The holding row is locked first, so two
deletes at once can't leave a holding with no amount. These are edits, not recorded
requests, as an entry's are; adding a holding or a new amount is one
(src/ava/holdings/saves.py). A custom kind (D61) follows src/ava/holdings/kind_choice.py.
The answer cache notices every change through the triggers on
holdings and holding_amounts (migration 0035), so nothing here writes around them.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final, TypedDict
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import holding_amounts, holdings
from ava.holdings.asset_units import is_priced, unit_fits
from ava.holdings.changes import HoldingDraftChange, check_change
from ava.holdings.fields import AmountFixFields, HoldingChangeFields
from ava.holdings.kind_choice import CUSTOM_KIND, check_custom_kind, kind_in_step
from ava.lists.change_problems import ChangeProblemError
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.request.gates import Admission
from ava.request.owners import owner_home_currency, person_zone

# A holding's name and kind can't be cleared: null for them means "leave it".
NOT_CLEARABLE: Final = ("name", "kind")


class HoldingColumnChanges(TypedDict, total=False):
    """The holdings columns a drawer change sets (HoldingChangeFields, as sent); a key
    holding None clears that column."""

    name: str
    description: str | None
    kind: HoldingKind
    custom_kind_id: uuid.UUID | None
    purchase_price_minor: int | None
    purchase_currency: str | None
    purchase_on: date | None
    yearly_rate_bps: int | None
    is_liquid: bool | None  # None: follows its kind again (D103)


class NoSuchHoldingError(Exception):
    """No such holding (or amount row) of this person's: the caller answers 404."""


@dataclass(frozen=True)
class HoldingRef:
    user_id: uuid.UUID
    holding_id: uuid.UUID


@dataclass(frozen=True)
class HoldingRow:
    """What the drawer's changes check of a holdings row."""

    side: HoldingSide
    kind: HoldingKind
    unit: str
    yearly_rate_bps: int | None  # None: no rate set
    added_on: date
    closed_on: date | None  # None while it is open


@dataclass(frozen=True)
class AmountRow:
    """One of a holding's dated amounts, a row of holding_amounts, for the drawer's history."""

    amount_id: uuid.UUID
    on_day: date
    amount_minor: int  # minor units of the holding's unit (src/ava/holdings/asset_units.py)
    created_at: datetime
    edited_at: datetime | None  # when a mistyped amount was fixed; None if never


@dataclass(frozen=True)
class PersonDay:
    """Where the person is: their home currency, their time zone, and today there."""

    home: str
    zone: ZoneInfo
    today: date


async def person_day(connection: AsyncConnection, user_id: uuid.UUID) -> PersonDay:
    home = await owner_home_currency(connection, Admission(None, None, user_id, None))
    zone = await person_zone(connection, user_id)
    return PersonDay(str(home), zone, datetime.now(zone).date())


def check_fits(kind: HoldingKind, unit: str, yearly_rate_bps: int | None, home: str) -> None:
    """The unit fits the kind (`asset_units.unit_fits`), and a priced kind takes no yearly
    rate, since a fetched price already moves (AS21)."""
    if not unit_fits(kind, unit, home):
        raise ChangeProblemError("unit_not_for_kind")
    if yearly_rate_bps is not None and is_priced(kind):
        raise ChangeProblemError("rate_on_a_priced_holding")


def check_not_future(day: date, today: date) -> None:
    if day > today:
        raise ChangeProblemError("in_the_future")


def check_added_today(day: date, today: date) -> None:
    """A holding counts from the day it is added: no back-dating (AS13, D54). An older value
    belongs in the purchase price and date (AS20). It also keeps the history short."""
    if day < today:
        raise ChangeProblemError("back_dated")
    check_not_future(day, today)


def check_day(day: date, added_on: date, today: date) -> None:
    """An amount counts from the day its holding was added, never back-dated (AS13)."""
    if day < added_on:
        raise ChangeProblemError("before_added")
    check_not_future(day, today)


async def locked_holding(connection: AsyncConnection, ref: HoldingRef) -> HoldingRow:
    """The person's holding, locked until the transaction ends."""
    found = await connection.execute(
        select(holdings)
        .where(holdings.c.holding_id == ref.holding_id, holdings.c.user_id == ref.user_id)
        .with_for_update()
    )
    row = found.mappings().first()
    if row is None:
        raise NoSuchHoldingError
    return HoldingRow(
        HoldingSide(row["side"]),
        HoldingKind(row["kind"]),
        row["unit"],
        row["yearly_rate_bps"],
        row["added_on"],
        row["closed_on"],
    )


async def _check_amount_of(
    connection: AsyncConnection, ref: HoldingRef, amount_id: uuid.UUID
) -> None:
    found = await connection.scalar(
        select(holding_amounts.c.amount_id).where(
            holding_amounts.c.amount_id == amount_id,
            holding_amounts.c.holding_id == ref.holding_id,
            holding_amounts.c.user_id == ref.user_id,
        )
    )
    if found is None:
        raise NoSuchHoldingError


def _set_fields(change: HoldingChangeFields) -> HoldingColumnChanges:
    """The fields the change sets: those sent, less a null name or kind."""
    sent = HoldingColumnChanges(**change.model_dump(exclude_unset=True))
    for field in NOT_CLEARABLE:
        if field in sent and sent.get(field) is None:
            del sent[field]
    return sent


async def change_holding(
    connection: AsyncConnection, ref: HoldingRef, change: HoldingChangeFields, day: PersonDay
) -> None:
    row = await locked_holding(connection, ref)
    sent = _set_fields(change)
    if row.side == HoldingSide.OWED:
        sent.pop("is_liquid", None)  # what is owed is never liquid (D95), so it keeps no answer
    values: HoldingColumnChanges = {**sent, **kind_in_step(sent.get(CUSTOM_KIND), sent)}
    kind = values.get("kind", row.kind)
    rate = values.get("yearly_rate_bps", row.yearly_rate_bps)
    named = HoldingDraftChange(
        kind=values.get("kind"),
        name=values.get("name"),
        description=values.get("description"),
        purchase_currency=values.get("purchase_currency"),
    )
    check_change(named, {"kind": kind, "side": row.side, "yearly_rate_bps": rate})
    custom_kind_id = values.get(CUSTOM_KIND)
    if custom_kind_id is not None:
        await check_custom_kind(connection, ref.user_id, custom_kind_id, row.side, row.unit)
    if "kind" in values or "yearly_rate_bps" in values:
        check_fits(kind, row.unit, rate, day.home)  # side and unit never change
    if values:
        await connection.execute(
            update(holdings).where(holdings.c.holding_id == ref.holding_id).values(**values)
        )


async def fix_amount(
    connection: AsyncConnection,
    ref: HoldingRef,
    amount_id: uuid.UUID,
    fix: AmountFixFields,
    day: PersonDay,
) -> None:
    """Fixes a mistyped row in place and marks it edited; a new value is a new row instead."""
    row = await locked_holding(connection, ref)
    await _check_amount_of(connection, ref, amount_id)
    values = fix.model_dump(exclude_none=True)
    if not values:
        return
    if "on_day" in values:
        check_day(values["on_day"], row.added_on, day.today)
    await connection.execute(
        update(holding_amounts)
        .where(holding_amounts.c.amount_id == amount_id)
        .values(**values, edited_at=func.now())
    )


async def delete_amount(connection: AsyncConnection, ref: HoldingRef, amount_id: uuid.UUID) -> None:
    """A holding keeps at least one amount: closing it is how it leaves the total."""
    await locked_holding(connection, ref)
    await _check_amount_of(connection, ref, amount_id)
    rows = await connection.scalar(
        select(func.count())
        .select_from(holding_amounts)
        .where(holding_amounts.c.holding_id == ref.holding_id)
    )
    if (rows or 0) <= 1:
        raise ChangeProblemError("last_amount")
    await connection.execute(
        delete(holding_amounts).where(holding_amounts.c.amount_id == amount_id)
    )


async def close_holding(
    connection: AsyncConnection, ref: HoldingRef, closed_on: date, day: PersonDay
) -> None:
    """Sold or paid off (AS8). Closing again moves the day, to fix a mistyped one."""
    row = await locked_holding(connection, ref)
    if closed_on < row.added_on:
        raise ChangeProblemError("closed_before_added")
    check_not_future(closed_on, day.today)
    await connection.execute(
        update(holdings).where(holdings.c.holding_id == ref.holding_id).values(closed_on=closed_on)
    )


async def amount_rows(connection: AsyncConnection, ref: HoldingRef) -> list[AmountRow]:
    """The holding's dated amounts, newest first, for the drawer's history."""
    found = await connection.execute(
        select(
            holding_amounts.c.amount_id,
            holding_amounts.c.on_day,
            holding_amounts.c.amount_minor,
            holding_amounts.c.created_at,
            holding_amounts.c.edited_at,
        )
        .where(
            holding_amounts.c.holding_id == ref.holding_id,
            holding_amounts.c.user_id == ref.user_id,
        )
        .order_by(holding_amounts.c.on_day.desc(), holding_amounts.c.created_at.desc())
    )
    return [
        AmountRow(
            row["amount_id"],
            row["on_day"],
            row["amount_minor"],
            row["created_at"],
            row["edited_at"],
        )
        for row in found.mappings()
    ]
