"""Synthetic people's holdings, for the offline suite's asset questions (slice A4, AS15b).

Each person the suite asks gets one holding of each common kind, and one of a kind of
their own ("Saham", D61), switched on, all made up and seeded (N4: real holdings are never
used for evaluation). Their amounts start on
1 September 2026, and the savings change on 20 November, so "net worth at the end of
October" and today's differ.

No price is written here: `prices` is shared, real data with listed sources only. Gold and
dollars are valued with whatever prices the database holds, so the suite works its expected
answers out with Yosan's own worth function after seeding (src/evals/asset_cases.py). The
worth function itself is checked to the rupiah by
tests/ava/holdings/test_worth_portfolios.py; this set checks that Ask quotes it.
"""

import random
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.content.asset_tables import (
    custom_holding_kinds,
    feature_choices,
    holding_amounts,
    holdings,
)
from ava.database.owner_scope import owner_for, scope_to
from ava.metadata.vocabulary import AgreementChannel, Feature, HoldingKind, HoldingSide
from ava.notices.assets import NOTICE_VERSION
from world.population import seeded_uuid

SEED = 54  # its own stream, apart from the ledgers' (D54 is the worth decision)
STARTED_ON = date(2026, 9, 1)
SAVINGS_CHANGED_ON = date(2026, 11, 20)
MILLIGRAMS_PER_GRAM = 1000
CENTS_PER_DOLLAR = 100
BASIS_POINTS_PER_PERCENT = 100
STOCKS_KIND = "Saham"  # each person's own kind (D61); Ask names a holding of it by this
STOCKS_LOOK = {"colour": "teal", "icon": "trending-up"}  # from the web's set


@dataclass(frozen=True)
class SeededHolding:
    holding_id: uuid.UUID
    side: HoldingSide
    kind: HoldingKind
    name: str
    unit: str
    amounts: tuple[tuple[date, int], ...]  # (on_day, amount in minor units), oldest first
    yearly_rate_bps: int | None = None
    custom_kind: str | None = None  # the name of the person's own kind it is of


@dataclass(frozen=True)
class Portfolio:
    user_id: uuid.UUID
    holdings: tuple[SeededHolding, ...]


def _juta(rng: random.Random, low: int, high: int) -> int:
    """Whole rupiah between `low` and `high` million, to the thousand."""
    return rng.randint(low * 1000, high * 1000) * 1000


Amounts = tuple[tuple[date, int], ...]


def _holding(
    rng: random.Random, kind: HoldingKind, name: str, unit: str, amounts: Amounts
) -> SeededHolding:
    side = HoldingSide.OWED if kind == HoldingKind.LOAN else HoldingSide.OWNED
    return SeededHolding(seeded_uuid(rng), side, kind, name, unit, amounts)


def _holdings(rng: random.Random) -> tuple[SeededHolding, ...]:
    savings = ((STARTED_ON, _juta(rng, 5, 80)), (SAVINGS_CHANGED_ON, _juta(rng, 5, 80)))
    gold_mg = rng.randint(5, 50) * MILLIGRAMS_PER_GRAM
    dollar_cents = rng.randint(100, 3000) * CENTS_PER_DOLLAR
    house = _holding(
        rng, HoldingKind.PROPERTY, "Rumah", "IDR", ((STARTED_ON, _juta(rng, 300, 900)),)
    )
    return (
        _holding(rng, HoldingKind.SAVINGS, "Tabungan BCA", "IDR", savings),
        _holding(rng, HoldingKind.CASH, "Dompet", "IDR", ((STARTED_ON, _juta(rng, 1, 5)),)),
        _holding(rng, HoldingKind.GOLD, "Emas Antam", "XAU", ((STARTED_ON, gold_mg),)),
        _holding(rng, HoldingKind.FOREIGN_CURRENCY, "Dolar", "USD", ((STARTED_ON, dollar_cents),)),
        # The house grows by the person's own yearly rate, so its line is an estimate.
        replace(house, yearly_rate_bps=rng.randint(3, 8) * BASIS_POINTS_PER_PERCENT),
        _holding(rng, HoldingKind.LOAN, "Cicilan motor", "IDR", ((STARTED_ON, _juta(rng, 2, 30)),)),
        replace(
            _holding(rng, HoldingKind.OTHER, "BBCA", "IDR", ((STARTED_ON, _juta(rng, 10, 200)),)),
            custom_kind=STOCKS_KIND,
        ),
    )


def build_portfolios(user_ids: list[uuid.UUID]) -> list[Portfolio]:
    rng = random.Random(SEED)
    return [Portfolio(user_id, _holdings(rng)) for user_id in user_ids]


Rows = list[dict[str, object]]


def custom_kind_id(user_id: uuid.UUID, name: str) -> uuid.UUID:
    """Seeded from the person and the name, so seeding twice adds nothing."""
    return uuid.uuid5(user_id, f"kind {name}")


def _kind_rows(portfolio: Portfolio, now: datetime) -> Rows:
    names = sorted({held.custom_kind for held in portfolio.holdings if held.custom_kind})
    return [
        {
            "kind_id": custom_kind_id(portfolio.user_id, name),
            "user_id": portfolio.user_id,
            "name": name,
            "side": HoldingSide.OWNED,
            **STOCKS_LOOK,
            "created_at": now,
        }
        for name in names
    ]


def _rows(portfolio: Portfolio, now: datetime) -> tuple[Rows, Rows]:
    holding_rows: Rows = []
    amount_rows: Rows = []
    for held in portfolio.holdings:
        holding_rows.append(
            {
                "holding_id": held.holding_id,
                "user_id": portfolio.user_id,
                "side": held.side,
                "kind": held.kind,
                "name": held.name,
                "unit": held.unit,
                "yearly_rate_bps": held.yearly_rate_bps,
                "custom_kind_id": (
                    custom_kind_id(portfolio.user_id, held.custom_kind)
                    if held.custom_kind
                    else None
                ),
                "added_on": held.amounts[0][0],
                "created_at": now,
            }
        )
        for on_day, amount_minor in held.amounts:
            amount_rows.append(
                {
                    # Seeded from the holding and day, so seeding twice adds nothing.
                    "amount_id": uuid.uuid5(held.holding_id, on_day.isoformat()),
                    "holding_id": held.holding_id,
                    "user_id": portfolio.user_id,
                    "on_day": on_day,
                    "amount_minor": amount_minor,
                    "request_id": uuid.uuid5(held.holding_id, "seeded"),
                    "created_at": now,
                }
            )
    return holding_rows, amount_rows


async def seed_portfolios(engine: AsyncEngine, portfolios: list[Portfolio]) -> None:
    """Switches assets on for each person and writes their holdings; twice adds nothing."""
    now = datetime.now(UTC)
    async with engine.begin() as connection:
        for portfolio in portfolios:
            # Row-level security (D38): Ava's login writes only the person it's scoped to.
            await scope_to(connection, owner_for(portfolio.user_id, None))
            choice = {
                "choice_id": uuid.uuid5(portfolio.user_id, "assets switched on"),
                "user_id": portfolio.user_id,
                "feature": Feature.ASSETS,
                "is_on": True,
                "notice_version": NOTICE_VERSION,
                "channel": AgreementChannel.WEB,
                "chosen_at": now,
            }
            switched_on = insert(feature_choices).values(**choice).on_conflict_do_nothing()
            await connection.execute(switched_on)
            holding_rows, amount_rows = _rows(portfolio, now)
            for table, rows in (
                (custom_holding_kinds, _kind_rows(portfolio, now)),
                (holdings, holding_rows),
                (holding_amounts, amount_rows),
            ):
                # No rows would run as INSERT ... DEFAULT VALUES, which row security refuses.
                if rows:
                    await connection.execute(insert(table).on_conflict_do_nothing(), rows)
