"""The worth function (D54, AS10-AS13), on hand-worked cases: each expected number is
worked out in the comment beside it."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from ava.holdings.worth import (
    Holding,
    Price,
    PriceBook,
    month_ends,
    months_between,
    worth_history,
    worth_on,
)
from ava.metadata.vocabulary import HoldingKind, HoldingSide

DAY = date(2026, 12, 13)
FETCHED = datetime(2026, 12, 13, 6, tzinfo=UTC)
PRICES = {
    ("XAU", "IDR"): Decimal("1600050"),  # a gram of gold
    ("USD", "IDR"): Decimal("16000.5"),
    ("JPY", "IDR"): Decimal("106.5"),
}


def _book(prices: dict[tuple[str, str], Decimal], fetched_at: datetime = FETCHED) -> PriceBook:
    def lookup(unit: str, home: str, day: date) -> Price | None:
        price = prices.get((unit, home))
        if price is None or fetched_at.date() > day:
            return None
        return Price(price, fetched_at, "test")

    return lookup


def _holding(
    kind: HoldingKind,
    unit: str,
    amount: int,
    side: HoldingSide = HoldingSide.OWNED,
    **changes: object,
) -> Holding:
    fields: dict[str, object] = {
        "holding_id": uuid.uuid4(),
        "side": side,
        "kind": kind,
        "name": kind.value,
        "unit": unit,
        "added_on": date(2026, 1, 1),
        "closed_on": None,
        "yearly_rate_bps": None,
        "amounts": [(date(2026, 1, 1), amount)],
    }
    return Holding(**(fields | changes))  # pyright: ignore[reportArgumentType]


def _value(holding: Holding, prices: dict[tuple[str, str], Decimal] = PRICES) -> int | None:
    return worth_on([holding], _book(prices), "IDR", DAY).lines[0].value


def test_ten_grams_of_gold_is_its_quantity_times_the_price() -> None:
    gold = _holding(HoldingKind.GOLD, "XAU", 10_000)  # 10,000 mg = 10 g
    assert _value(gold) == 16_000_500  # 10 x 1,600,050


def test_dollars_are_converted_then_rounded_once() -> None:
    dollars = _holding(HoldingKind.FOREIGN_CURRENCY, "USD", 50_050)  # $500.50
    assert _value(dollars) == 8_008_250  # 500.50 x 16,000.5 = 8,008,250.25


def test_a_half_rounds_up() -> None:
    one_yen = _holding(HoldingKind.SAVINGS, "JPY", 1)
    assert _value(one_yen) == 107  # 1 x 106.5, half up: not 106


def test_owed_is_taken_from_owned() -> None:
    gold = _holding(HoldingKind.GOLD, "XAU", 10_000)
    loan = _holding(HoldingKind.LOAN, "IDR", 2_000_000, side=HoldingSide.OWED)
    worth = worth_on([gold, loan], _book(PRICES), "IDR", DAY)
    assert (worth.owned, worth.owed, worth.net) == (16_000_500, 2_000_000, 14_000_500)


def test_a_yearly_rate_compounds_once_a_month() -> None:
    land = _holding(HoldingKind.PROPERTY, "IDR", 100_000_000, yearly_rate_bps=1200)
    a_year = worth_on([land], _book(PRICES), "IDR", date(2027, 1, 1)).lines[0]
    half = worth_on([land], _book(PRICES), "IDR", date(2026, 7, 1)).lines[0]
    assert (a_year.value, a_year.is_estimate) == (112_000_000, True)  # 100m x 1.12
    assert half.value == 105_830_052  # 100m x 1.12^(6/12) = 105,830,052.44


def test_a_holding_with_no_price_yet_is_left_out_and_counted() -> None:
    riyals = _holding(HoldingKind.FOREIGN_CURRENCY, "SAR", 10_000)
    gold = _holding(HoldingKind.GOLD, "XAU", 1_000)
    worth = worth_on([riyals, gold], _book(PRICES), "IDR", DAY)
    assert (worth.owned, worth.excluded) == (1_600_050, 1)
    assert worth.lines[0].value is None


def test_a_price_over_3_days_old_is_marked_stale() -> None:
    gold = _holding(HoldingKind.GOLD, "XAU", 1_000)
    three_days = worth_on([gold], _book(PRICES, datetime(2026, 12, 10, tzinfo=UTC)), "IDR", DAY)
    four_days = worth_on([gold], _book(PRICES, datetime(2026, 12, 9, tzinfo=UTC)), "IDR", DAY)
    assert (three_days.lines[0].is_stale, four_days.lines[0].is_stale) == (False, True)


def test_a_closed_holding_leaves_the_total_after_it_closes() -> None:
    car = _holding(HoldingKind.VEHICLE, "IDR", 50_000_000, closed_on=date(2026, 11, 30))
    on_the_day = worth_on([car], _book(PRICES), "IDR", date(2026, 11, 30))
    after = worth_on([car], _book(PRICES), "IDR", date(2026, 12, 1))
    assert (on_the_day.owned, after.owned) == (50_000_000, 0)


def test_the_latest_amount_on_or_before_the_day_is_used() -> None:
    savings = _holding(
        HoldingKind.SAVINGS,
        "IDR",
        0,
        amounts=[(date(2026, 1, 1), 1_000_000), (date(2026, 12, 1), 3_000_000)],
    )
    november = worth_on([savings], _book(PRICES), "IDR", date(2026, 11, 30))
    assert (november.owned, _value(savings)) == (1_000_000, 3_000_000)


def test_history_is_each_month_end_since_the_first_holding_then_today() -> None:
    later = _holding(HoldingKind.CASH, "IDR", 500_000, added_on=date(2026, 11, 10))
    earlier = _holding(HoldingKind.CASH, "IDR", 100_000, added_on=date(2026, 10, 15))
    history = worth_history([later, earlier], _book(PRICES), "IDR", DAY)
    assert [point.day for point in history] == [date(2026, 10, 31), date(2026, 11, 30), DAY]
    assert [point.owned for point in history] == [100_000, 600_000, 600_000]


def test_whole_months_count_only_once_the_day_comes_round() -> None:
    assert months_between(date(2026, 1, 15), date(2026, 3, 14)) == 1
    assert months_between(date(2026, 1, 15), date(2026, 3, 15)) == 2
    assert months_between(date(2026, 8, 31), date(2026, 9, 30)) == 1  # September has no 31st
    assert months_between(date(2026, 8, 31), date(2026, 9, 29)) == 0
    assert month_ends(date(2026, 12, 2), DAY) == [DAY]


def test_a_line_says_the_day_of_the_amount_it_used() -> None:
    savings = _holding(
        HoldingKind.SAVINGS,
        "IDR",
        1_000,
        amounts=[
            (date(2026, 1, 1), 1_000),
            (date(2026, 12, 2), 2_000),
            (date(2026, 12, 20), 3_000),
        ],
    )
    line = worth_on([savings], _book(PRICES), "IDR", DAY).lines[0]
    assert (line.amount_on, line.amount_minor) == (date(2026, 12, 2), 2_000)
