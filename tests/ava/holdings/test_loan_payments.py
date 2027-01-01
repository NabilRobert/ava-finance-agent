"""What is left of a loan (D162): the last typed amount less the payments made since. Hand-worked
cases, each expected number worked out in the comment beside it."""

import uuid
from datetime import date

from ava.holdings.worth import Holding, LoanPayment, PriceBook, worth_on
from ava.metadata.vocabulary import HoldingKind, HoldingSide

TYPED_ON = date(2026, 12, 1)
PAID_ON = date(2027, 1, 1)


def _no_prices(_unit: str, _home: str, _day: date) -> None:
    return None


NO_PRICES: PriceBook = _no_prices


def _loan(
    amounts: list[tuple[date, int]], payments: list[LoanPayment], yearly_rate_bps: int | None = None
) -> Holding:
    return Holding(
        holding_id=uuid.uuid4(),
        side=HoldingSide.OWED,
        kind=HoldingKind.LOAN,
        name="motor",
        unit="IDR",
        added_on=TYPED_ON,
        closed_on=None,
        yearly_rate_bps=yearly_rate_bps,
        amounts=amounts,
        payments=payments,
    )


def _owed(loan: Holding, day: date) -> int:
    return worth_on([loan], NO_PRICES, "IDR", day).owed


def test_a_loan_goes_down_by_each_payment_from_the_day_it_was_made() -> None:
    first = LoanPayment(PAID_ON, 1_200_000, typed_position=0)
    second = LoanPayment(date(2027, 2, 1), 1_200_000, typed_position=0)
    loan = _loan([(TYPED_ON, 15_000_000)], [first, second])
    assert _owed(loan, date(2026, 12, 31)) == 15_000_000  # not paid yet
    assert _owed(loan, PAID_ON) == 13_800_000  # 15,000,000 - 1,200,000
    assert _owed(loan, date(2027, 2, 1)) == 12_600_000  # less another 1,200,000


def test_a_new_typed_amount_starts_the_count_again() -> None:
    paid_before = LoanPayment(PAID_ON, 1_200_000, typed_position=0)
    paid_after = LoanPayment(date(2027, 2, 1), 1_000_000, typed_position=1)
    amounts = [(TYPED_ON, 15_000_000), (date(2027, 1, 20), 14_000_000)]
    loan = _loan(amounts, [paid_before, paid_after])
    assert _owed(loan, date(2027, 1, 20)) == 14_000_000  # as typed: the old payment is in it
    assert _owed(loan, date(2027, 2, 1)) == 13_000_000  # 14,000,000 - 1,000,000
    assert _owed(loan, date(2027, 1, 10)) == 13_800_000  # the past keeps its own sum


def test_a_loan_never_goes_below_zero() -> None:
    loan = _loan([(TYPED_ON, 1_000_000)], [LoanPayment(PAID_ON, 1_200_000, typed_position=0)])
    line = worth_on([loan], NO_PRICES, "IDR", PAID_ON).lines[0]
    assert (line.amount_minor, line.value) == (0, 0)


def test_with_a_yearly_rate_each_payment_stops_growing_the_loan_from_its_day() -> None:
    halfway = LoanPayment(date(2027, 6, 1), 1_000_000, typed_position=0)
    loan = _loan([(TYPED_ON, 10_000_000)], [halfway], yearly_rate_bps=1_000)  # 10% a year
    # A year on: 10,000,000 x 1.1 = 11,000,000. The payment's half year: 1,000,000 x 1.1^0.5
    # = 1,048,808.85. Left: 9,951,191.15.
    line = worth_on([loan], NO_PRICES, "IDR", date(2027, 12, 1)).lines[0]
    assert (line.value, line.is_estimate) == (9_951_191, True)


def test_with_a_yearly_rate_a_loan_paid_in_full_is_not_below_zero() -> None:
    paid = LoanPayment(TYPED_ON, 1_000_000, typed_position=0)
    loan = _loan([(TYPED_ON, 1_000_000)], [paid, paid], yearly_rate_bps=1_000)
    assert _owed(loan, date(2027, 12, 1)) == 0
