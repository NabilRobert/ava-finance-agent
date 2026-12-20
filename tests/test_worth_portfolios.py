"""About 50 synthetic portfolios with a fixed price table (assets phase 3: "net worth
differs from the worked answer: 0 difference").

The answers come from a reference written apart from src/ava/holdings/worth.py, in exact fractions
(fractions.Fraction), with its own month count and rounding; a yearly rate goes through
exp(m/12 x ln(1 + r)) instead of repeated monthly powers. Every line, every total and
every month end must match it exactly. All made up; no real holdings (N4).
"""

import random
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal, localcontext
from fractions import Fraction

from ava.holdings.asset_units import CURRENCY_DIGITS
from ava.holdings.worth import Holding, Price, worth_history
from ava.metadata.vocabulary import HoldingKind, HoldingSide

SEED = 20261213
PORTFOLIOS = 50
TODAY = date(2026, 12, 13)
FETCHED = datetime(2026, 1, 1, tzinfo=UTC)  # before every day valued: always found
# Rupiah per unit; MYR has none, so its holdings show "no price yet".
PRICES_IN_IDR = {
    "XAU": Decimal("1600050.123456789012"),
    "XAG": Decimal("18843.987654321098"),
    "USD": Decimal("16000.5"),
    "SGD": Decimal("11873.000000000001"),
    "EUR": Decimal("17391.304347826087"),
    "AUD": Decimal("10667.333333333333"),
    "CNY": Decimal("2222.291666666667"),
    "SAR": Decimal("4266.8"),
    "JPY": Decimal("106.493848"),
}
TYPED_KINDS = [
    kind
    for kind in HoldingKind
    if kind not in {HoldingKind.FOREIGN_CURRENCY, HoldingKind.GOLD, HoldingKind.SILVER}
]
OWED_KINDS = {HoldingKind.LOAN}


def _book(unit: str, home: str, _day: date) -> Price | None:
    price = PRICES_IN_IDR.get(unit) if home == "IDR" else None
    return None if price is None else Price(price, FETCHED, "test")


def _random_day(rng: random.Random, start: date, end: date) -> date:
    return date.fromordinal(rng.randint(start.toordinal(), end.toordinal()))


def _priced(rng: random.Random) -> tuple[HoldingKind, str, int]:
    kind = rng.choice([HoldingKind.GOLD, HoldingKind.SILVER, HoldingKind.FOREIGN_CURRENCY])
    if kind == HoldingKind.GOLD:
        return kind, "XAU", rng.randint(1, 250_000)  # up to 250 g, in mg
    if kind == HoldingKind.SILVER:
        return kind, "XAG", rng.randint(1, 2_000_000)
    return (
        kind,
        rng.choice(["USD", "SGD", "EUR", "AUD", "CNY", "SAR", "MYR"]),
        rng.randint(1, 5_000_000),
    )


def _typed(rng: random.Random) -> tuple[HoldingKind, str, int]:
    unit = rng.choice(["IDR", "IDR", "IDR", "JPY", "USD", "MYR"])
    top = 3_000_000_000 if unit == "IDR" else 50_000_000
    return rng.choice(TYPED_KINDS), unit, rng.randint(1, top)


def _holding(rng: random.Random) -> Holding:
    kind, unit, amount = _priced(rng) if rng.random() < 0.4 else _typed(rng)
    added = _random_day(rng, date(2025, 1, 1), TODAY)
    updates = sorted(_random_day(rng, added, TODAY) for _ in range(rng.randint(0, 3)))
    amounts = [(added, amount), *((day, rng.randint(1, amount * 2)) for day in updates)]
    is_rated = kind in TYPED_KINDS and rng.random() < 0.3
    is_closed = rng.random() < 0.15
    return Holding(
        holding_id=uuid.uuid4(),
        side=HoldingSide.OWED if kind in OWED_KINDS else HoldingSide.OWNED,
        kind=kind,
        name=kind.value,
        unit=unit,
        added_on=added,
        closed_on=_random_day(rng, added, TODAY) if is_closed else None,
        yearly_rate_bps=rng.randint(-5000, 5000) if is_rated else None,
        amounts=amounts,
    )


def _portfolios() -> list[list[Holding]]:
    rng = random.Random(SEED)
    return [[_holding(rng) for _ in range(rng.randint(1, 12))] for _ in range(PORTFOLIOS)]


# The reference: written apart from src/ava/holdings/worth.py, in exact fractions.


def _whole(amount: int, unit: str) -> Fraction:
    divisor = 1000 if unit in {"XAU", "XAG"} else 10 ** CURRENCY_DIGITS[unit]
    return Fraction(amount, divisor)


def _months(start: date, end: date) -> int:
    """Counts month boundaries one by one; a boundary past a short month's end is its last day."""
    count = 0
    while True:
        year, month = divmod(start.month - 1 + count + 1, 12)
        year, month = start.year + year, month + 1
        last = (date(year + month // 12, month % 12 + 1, 1) - date.resolution).day
        if date(year, month, min(start.day, last)) > end:
            return count
        count += 1


def _growth(rate_bps: int, months: int) -> Fraction:
    with localcontext() as context:
        context.prec = 60
        exponent = Decimal(months) / 12 * (1 + Decimal(rate_bps) / 10_000).ln()
        return Fraction(exponent.exp())


def _reference_value(holding: Holding, day: date) -> int | None:
    on_day, amount = [entry for entry in holding.amounts if entry[0] <= day][-1]
    value = _whole(amount, holding.unit)
    if holding.yearly_rate_bps:
        value *= _growth(holding.yearly_rate_bps, _months(on_day, day))
    if holding.unit != "IDR":
        price = PRICES_IN_IDR.get(holding.unit)
        if price is None:
            return None
        value *= Fraction(price)
    return int(value + Fraction(1, 2)) if value >= 0 else -int(-value + Fraction(1, 2))


def _counts(holding: Holding, day: date) -> bool:
    has_amount = any(entry[0] <= day for entry in holding.amounts)
    is_open = holding.closed_on is None or day <= holding.closed_on
    return holding.added_on <= day and has_amount and is_open


def _reference(holdings: list[Holding], day: date) -> tuple[int, int, int]:
    owned = owed = excluded = 0
    for holding in (holding for holding in holdings if _counts(holding, day)):
        value = _reference_value(holding, day)
        if value is None:
            excluded += 1
        elif holding.side == HoldingSide.OWED:
            owed += value
        else:
            owned += value
    return owned, owed, excluded


def test_every_portfolio_matches_the_reference_at_every_month_end_and_today() -> None:
    checked_points = 0
    for holdings in _portfolios():
        for point in worth_history(holdings, _book, "IDR", TODAY):
            assert (point.owned, point.owed, point.excluded) == _reference(holdings, point.day)
            assert point.owned + 0 == sum(
                line.value or 0 for line in point.lines if line.holding.side == HoldingSide.OWNED
            )
            checked_points += 1
    assert checked_points > PORTFOLIOS * 10  # each portfolio is checked month by month


def test_the_portfolios_cover_every_case_the_function_handles() -> None:
    holdings = [holding for portfolio in _portfolios() for holding in portfolio]
    assert {holding.kind for holding in holdings} == set(HoldingKind)
    assert any(holding.yearly_rate_bps for holding in holdings)
    assert any(holding.closed_on for holding in holdings)
    assert any(holding.unit == "MYR" for holding in holdings)  # no price yet
    assert any(len(holding.amounts) > 1 for holding in holdings)  # updated amounts
