"""A person's worth from the database (D54): their opt-in, holdings and the prices those
need, handed to the worth function (src/ava/holdings/worth.py).

Holdings are read only while the person has assets switched on (D51, AS16): the newest
feature_choices row is the setting. The caller scopes the connection to the person
(`owner_scope.scope_to`), so row-level security backs the owner filter here.
"""

import bisect
import uuid
from datetime import date

from sqlalchemy import RowMapping, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import (
    custom_holding_kinds,
    feature_choices,
    holding_amounts,
    holdings,
    kind_liquidity,
    prices,
)
from ava.holdings.loan_payments import TypedAt, payments_by_loan
from ava.holdings.worth import (
    Holding,
    LoanPayment,
    Price,
    PriceBook,
    Worth,
    worth_history,
    worth_on,
)
from ava.metadata.vocabulary import Feature, HoldingKind, HoldingSide


async def newest_choice(
    connection: AsyncConnection, user_id: uuid.UUID, feature: Feature
) -> RowMapping | None:
    """The person's newest feature_choices row for the feature (is_on, chosen_at, channel,
    notice_version)."""
    found = await connection.execute(
        select(
            feature_choices.c.is_on,
            feature_choices.c.chosen_at,
            feature_choices.c.channel,
            feature_choices.c.notice_version,
        )
        .where(feature_choices.c.user_id == user_id, feature_choices.c.feature == feature)
        .order_by(feature_choices.c.chosen_at.desc())
        .limit(1)
    )
    return found.mappings().first()


async def is_switched_on(connection: AsyncConnection, user_id: uuid.UUID, feature: Feature) -> bool:
    """The person's newest choice for the feature; off when they never chose."""
    newest = await newest_choice(connection, user_id, feature)
    return newest is not None and bool(newest["is_on"])


def _kind_answer(row: RowMapping) -> bool | None:
    """The person's answer for the holding's kind (D95, D103): their own kind's switch, or
    what they chose for a fixed kind; None when they never chose for a fixed kind."""
    if row["custom_kind_id"] is not None:
        return bool(row["custom_kind_is_liquid"])
    return row["fixed_kind_is_liquid"]


def _holding(
    row: RowMapping, amounts: list[tuple[date, int]], payments: list[LoanPayment]
) -> Holding:
    return Holding(
        holding_id=row["holding_id"],
        side=HoldingSide(row["side"]),
        kind=HoldingKind(row["kind"]),
        name=row["name"],
        unit=row["unit"],
        added_on=row["added_on"],
        closed_on=row["closed_on"],
        yearly_rate_bps=row["yearly_rate_bps"],
        amounts=amounts,
        purchase_price_minor=row["purchase_price_minor"],
        purchase_currency=row["purchase_currency"],
        purchase_on=row["purchase_on"],
        custom_kind_id=row["custom_kind_id"],
        custom_kind_name=row["custom_kind_name"],
        is_kind_liquid=_kind_answer(row),
        is_liquid_chosen=row["is_liquid"],
        description=row["description"],
        payments=payments,
    )


async def load_holdings(
    connection: AsyncConnection, user_id: uuid.UUID, only: uuid.UUID | None = None
) -> list[Holding]:
    """The person's holdings with their dated amounts, a loan's payments (D162), and the name
    of each one's custom kind (D61); just the one holding when `only`."""
    owned = holdings.c.user_id == user_id
    dated_owned = holding_amounts.c.user_id == user_id
    if only is not None:
        owned = owned & (holdings.c.holding_id == only)
        dated_owned = dated_owned & (holding_amounts.c.holding_id == only)
    with_kinds = holdings.outerjoin(
        custom_holding_kinds, custom_holding_kinds.c.kind_id == holdings.c.custom_kind_id
    ).outerjoin(
        kind_liquidity,
        (kind_liquidity.c.user_id == holdings.c.user_id)
        & (kind_liquidity.c.kind == holdings.c.kind),
    )
    found = select(
        holdings,
        custom_holding_kinds.c.name.label("custom_kind_name"),
        custom_holding_kinds.c.is_liquid.label("custom_kind_is_liquid"),  # None: a fixed kind
        kind_liquidity.c.is_liquid.label("fixed_kind_is_liquid"),  # None: never chosen
    )
    rows = (await connection.execute(found.select_from(with_kinds).where(owned))).mappings().all()
    dated = await connection.execute(
        select(
            holding_amounts.c.holding_id,
            holding_amounts.c.on_day,
            holding_amounts.c.amount_minor,
            holding_amounts.c.created_at,
        )
        .where(dated_owned)
        .order_by(holding_amounts.c.on_day, holding_amounts.c.created_at)
    )
    amounts: dict[uuid.UUID, list[tuple[date, int]]] = {}
    typed: dict[uuid.UUID, list[TypedAt]] = {}
    for holding_id, on_day, amount_minor, created_at in dated:
        amounts.setdefault(holding_id, []).append((on_day, amount_minor))
        typed.setdefault(holding_id, []).append((on_day, created_at))
    payments = await payments_by_loan(connection, user_id, typed)
    return [
        _holding(row, amounts.get(row["holding_id"], []), payments.get(row["holding_id"], []))
        for row in rows
    ]


async def load_price_book(connection: AsyncConnection, units: set[str], home: str) -> PriceBook:
    """Every stored price of these units in `home`, looked up by day: the last on or before."""
    rows = await connection.execute(
        select(prices.c.unit, prices.c.price, prices.c.fetched_at, prices.c.source)
        .where(prices.c.unit.in_(units), prices.c.currency == home)
        .order_by(prices.c.fetched_at)
    )
    by_unit: dict[str, list[Price]] = {}
    for unit, price, fetched_at, source in rows:
        by_unit.setdefault(unit, []).append(Price(price, fetched_at, str(source)))
    days = {
        unit: [found.fetched_at.date() for found in found_list]
        for unit, found_list in by_unit.items()
    }

    def lookup(unit: str, wanted_home: str, day: date) -> Price | None:
        if wanted_home != home or unit not in by_unit:
            return None
        position = bisect.bisect_right(days[unit], day)
        return by_unit[unit][position - 1] if position else None

    return lookup


async def _ready(
    connection: AsyncConnection, user_id: uuid.UUID, home: str
) -> tuple[list[Holding], PriceBook] | None:
    if not await is_switched_on(connection, user_id, Feature.ASSETS):
        return None
    owned = await load_holdings(connection, user_id)
    book = await load_price_book(connection, {holding.unit for holding in owned}, home)
    return owned, book


async def worth_for(
    connection: AsyncConnection, user_id: uuid.UUID, home: str, day: date
) -> Worth | None:
    """The person's worth on `day`; None while assets are switched off."""
    ready = await _ready(connection, user_id, home)
    return None if ready is None else worth_on(*ready, home, day)


async def history_for(
    connection: AsyncConnection, user_id: uuid.UUID, home: str, today: date
) -> list[Worth] | None:
    """Each month end since the first holding was added, plus today; None while switched off."""
    ready = await _ready(connection, user_id, home)
    return None if ready is None else worth_history(*ready, home, today)
