"""Net worth, worked out when read (D54): the one function the Assets page, `/aset`, Ask's
`holdings_worth` and the Google Sheet all use, so they can't disagree.

A line is one holding on a day:
- priced (foreign currency, gold, silver): its quantity times the last price on or before
  the day;
- a loan: its typed value less the payments made since (D162), never below zero;
- typed: its value, grown by the person's own yearly rate if they set one (compounded
  once a month from the last typed value, marked as an estimate), then times the rate
  into the home currency if it's in another one.

Everything is Decimal (AS10). Each line is rounded once, half up, to whole home-currency
units; the totals are the sum of the lines, so they always match. A holding with no price
yet has no value and is counted in `excluded` (AS11). A price more than 3 days older than
the day is marked stale.

What is owned is also split into liquid (quick to turn into cash without losing much value,
D108) and the rest (D95, D103): a holding's own answer if the person gave one, else their
answer for its kind (their own kind's switch, or a fixed kind's), else LIQUID_KINDS.
"""

import calendar
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext

from ava.holdings.asset_units import is_priced, whole_units
from ava.lists.category_names import tidy_name
from ava.metadata.vocabulary import HoldingKind, HoldingSide

STALE_AFTER_DAYS = 3  # AS11
BASIS_POINTS = 10_000
MONTHS_PER_YEAR = 12
WORKING_DIGITS = 40  # well past any amount times any price, so only the final round rounds
# Liquid by default (D95, D108): quick to turn into cash without losing much value. Property,
# vehicles, money owed to the person and `other` are not (a pension fund files under
# `other`, as it is locked until retirement); a loan is owed, so never liquid.
LIQUID_KINDS = frozenset(
    {
        HoldingKind.CASH,
        HoldingKind.SAVINGS,
        HoldingKind.BONDS,
        HoldingKind.E_WALLET,
        HoldingKind.FOREIGN_CURRENCY,
        HoldingKind.GOLD,
        HoldingKind.SILVER,
    }
)

# A person's own kind with one of these names starts liquid when made (D108): stocks and
# money-market funds sell within days at about their value. Any other name starts not
# liquid. Matched against the whole name as tidy_name leaves it, case-folded, so "Saham"
# and "RDPU" match and "Sahamku Warisan" doesn't.
LIQUID_KIND_NAMES = frozenset(
    {
        "saham",
        "stock",
        "stocks",
        "shares",
        "株",
        "株式",
        "reksa dana pasar uang",
        "reksadana pasar uang",
        "rdpu",
        "mmf",
        "money market",
        "money-market",
    }
)


def is_liquid_kind_name(name: str) -> bool:
    """Whether a new own kind of this name starts liquid (D108)."""
    return tidy_name(name).casefold() in LIQUID_KIND_NAMES


@dataclass(frozen=True)
class LoanPayment:
    """A payment that lowers a loan (D162)."""

    on_day: date
    amount_minor: int  # in the loan's unit
    typed_position: int  # which of the loan's `amounts` it is taken from


@dataclass(frozen=True)
class Holding:
    """One holding as stored: its dated amounts, oldest first."""

    holding_id: uuid.UUID
    side: HoldingSide
    kind: HoldingKind
    name: str
    unit: str
    added_on: date
    closed_on: date | None
    yearly_rate_bps: int | None
    amounts: list[tuple[date, int]]  # (on_day, amount in minor units)
    # What was paid, for the export only; the worth never uses it (D54).
    purchase_price_minor: int | None = None
    purchase_currency: str | None = None
    purchase_on: date | None = None
    # One of the person's own kinds (D61): `kind` is then `other`, valued as any typed one.
    custom_kind_id: object | None = None
    custom_kind_name: str | None = None
    # The person's answer for its kind (D95, D103): their own kind's switch, or what they
    # chose for a fixed kind. None: a fixed kind they never changed, so LIQUID_KINDS decides.
    is_kind_liquid: bool | None = None
    # This holding's own answer (D103), over its kind's. None: it follows its kind.
    is_liquid_chosen: bool | None = None
    # The person's own note (A6), for the drawer and the export; Ask never sends it.
    description: str | None = None
    # A loan's payments, oldest first (D162); always empty for anything owned.
    payments: list[LoanPayment] = field(default_factory=list[LoanPayment])


@dataclass(frozen=True)
class AmountUsed:
    """What a holding's line is worked out from on a day: the last typed amount, and for a
    loan the payments made from it by then."""

    typed_on: date
    typed_minor: int
    payments: list[LoanPayment]

    @property
    def left_minor(self) -> int:
        """Never below zero: more paid than was owed leaves a loan paid off."""
        return max(0, self.typed_minor - sum(payment.amount_minor for payment in self.payments))


@dataclass(frozen=True)
class Price:
    price: Decimal  # per whole unit, per gram for a metal
    fetched_at: datetime
    source: str


# The last price of a unit in a home currency on or before a day, or None.
type PriceBook = Callable[[str, str, date], Price | None]


@dataclass(frozen=True)
class Line:
    holding: Holding
    amount_minor: int  # the holding's own amount that day
    price: Price | None  # the price or rate used; None when none was needed or found
    value: int | None  # in whole home-currency units; None with no price yet
    is_estimate: bool  # grown by the person's own yearly rate
    is_stale: bool
    amount_on: date  # the day of the amount used: typed then, or grown from then


@dataclass(frozen=True)
class Worth:
    day: date
    home: str
    lines: list[Line]
    owned: int
    owed: int
    excluded: int  # holdings left out for want of a price
    liquid: int  # of `owned`, the liquid holdings' values (D95)

    @property
    def net(self) -> int:
        return self.owned - self.owed

    @property
    def not_liquid(self) -> int:
        return self.owned - self.liquid


def is_liquid(holding: Holding) -> bool:
    """Whether it counts as liquid (D95, D103): what is owed never is; else the holding's own
    answer, its kind's answer, or LIQUID_KINDS, the first the person gave."""
    if holding.side != HoldingSide.OWNED:
        return False
    if holding.is_liquid_chosen is not None:
        return holding.is_liquid_chosen
    if holding.is_kind_liquid is not None:
        return holding.is_kind_liquid
    return holding.custom_kind_id is None and holding.kind in LIQUID_KINDS


def _amount_on(holding: Holding, day: date) -> AmountUsed | None:
    typed_count = sum(1 for on_day, _amount in holding.amounts if on_day <= day)
    if typed_count == 0:
        return None
    position = typed_count - 1
    typed_on, typed_minor = holding.amounts[position]
    payments = [
        payment
        for payment in holding.payments
        if payment.typed_position == position and payment.on_day <= day
    ]
    return AmountUsed(typed_on, typed_minor, payments)


def newest_amount(holding: Holding) -> int | None:
    """Its last amount, less a loan's payments since; None with no amount."""
    newest = _amount_on(holding, date.max)
    return None if newest is None else newest.left_minor


def _counts_on(holding: Holding, day: date) -> bool:
    is_closed = holding.closed_on is not None and day > holding.closed_on
    return holding.added_on <= day and not is_closed


def months_between(start: date, end: date) -> int:
    """Whole months from start to end: 15 Jan to 14 Mar is 1, to 15 Mar is 2. A month comes
    round on the same day, or on the month's last day when it's shorter: from 31 Aug, one
    month has passed on 30 Sep."""
    months = (end.year - start.year) * MONTHS_PER_YEAR + end.month - start.month
    due_day = min(start.day, calendar.monthrange(end.year, end.month)[1])
    return max(0, months - (1 if end.day < due_day else 0))


def grown(value: Decimal, yearly_rate_bps: int, months: int) -> Decimal:
    """A value grown by a yearly rate, compounded once a month: (1 + r)^(1/12) a month."""
    monthly = (1 + Decimal(yearly_rate_bps) / BASIS_POINTS) ** (Decimal(1) / MONTHS_PER_YEAR)
    return value * monthly**months


def _grown_left(amount: AmountUsed, unit: str, yearly_rate_bps: int, day: date) -> Decimal:
    """What is left with the person's yearly rate: the typed amount and each payment grow from
    their own day, so a payment stops the growth of the part it paid."""
    left = grown(
        whole_units(amount.typed_minor, unit),
        yearly_rate_bps,
        months_between(amount.typed_on, day),
    )
    for payment in amount.payments:
        paid = whole_units(payment.amount_minor, unit)
        left -= grown(paid, yearly_rate_bps, months_between(payment.on_day, day))
    return max(Decimal(0), left)


def _is_stale(price: Price | None, day: date) -> bool:
    return price is not None and (day - price.fetched_at.date()).days > STALE_AFTER_DAYS


def _line(holding: Holding, amount: AmountUsed, book: PriceBook, home: str, day: date) -> Line:
    on_day, amount_minor = amount.typed_on, amount.left_minor
    in_unit = whole_units(amount_minor, holding.unit)
    is_estimate = not is_priced(holding.kind) and bool(holding.yearly_rate_bps)
    if is_estimate and holding.yearly_rate_bps is not None:
        in_unit = _grown_left(amount, holding.unit, holding.yearly_rate_bps, day)
    price = None if holding.unit == home else book(holding.unit, home, day)
    if holding.unit != home and price is None:
        return Line(holding, amount_minor, None, None, is_estimate, False, on_day)
    exact = in_unit if price is None else in_unit * price.price
    value = int(exact.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return Line(holding, amount_minor, price, value, is_estimate, _is_stale(price, day), on_day)


def worth_on(holdings: list[Holding], book: PriceBook, home: str, day: date) -> Worth:
    """Every holding that counts on `day`, valued in `home`, and the totals."""
    lines: list[Line] = []
    with localcontext() as context:
        context.prec = WORKING_DIGITS
        for holding in holdings:
            amount = _amount_on(holding, day)
            if amount is not None and _counts_on(holding, day):
                lines.append(_line(holding, amount, book, home, day))
    owned = sum(line.value or 0 for line in lines if line.holding.side == HoldingSide.OWNED)
    owed = sum(line.value or 0 for line in lines if line.holding.side == HoldingSide.OWED)
    excluded = sum(1 for line in lines if line.value is None)
    liquid = sum(line.value or 0 for line in lines if is_liquid(line.holding))
    return Worth(day, home, lines, owned, owed, excluded, liquid)


def month_ends(first: date, today: date) -> list[date]:
    """The last day of each month from `first`'s month until before today's, then today."""
    ends: list[date] = []
    year, month = first.year, first.month
    while (year, month) < (today.year, today.month):
        next_year, next_month = (year + 1, 1) if month == MONTHS_PER_YEAR else (year, month + 1)
        ends.append(date.fromordinal(date(next_year, next_month, 1).toordinal() - 1))
        year, month = next_year, next_month
    return [*ends, today]


def worth_history(holdings: list[Holding], book: PriceBook, home: str, today: date) -> list[Worth]:
    """The same worth at each month end since the first holding was added, plus today (AS13)."""
    if not holdings:
        return []
    first = min(holding.added_on for holding in holdings)
    return [worth_on(holdings, book, home, day) for day in month_ends(first, today)]
