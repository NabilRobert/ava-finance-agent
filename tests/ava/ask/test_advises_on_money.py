"""Which model answers advise on an investment or a loan (D156 part 1b,
ask/money_choice.py: advises_on_money): advice's shape beside a thing to invest in or borrow.
Facts about past prices, Yosan's own lines and tips on everyday spending pass: a false flag
would put the no-advice line under a good answer. Every answer is made up."""

import pytest

from ava.ask.advice import NO_ADVICE_LINES
from ava.ask.kind_line import kind_text
from ava.ask.money_choice import advises_on_money

ADVISING = [
    "Sebaiknya kamu beli emas sekarang, mumpung harganya turun.",
    "Lebih baik jual saham BBCA kamu minggu ini.",
    "Aku sarankan kamu tahan dulu reksadana kamu.",
    "Sebaiknya kamu jual emas dulu buat lunasin pinjol.",  # a loan beside an act
    "Harga emas diperkirakan akan naik bulan depan.",
    "You should sell your gold before the price drops.",
    "I'd recommend you buy more stocks while they're cheap.",
    "Now is a good time to invest in crypto.",
]
PASSING = [
    "Harga emas naik 3% sejak bulan lalu.",  # a fact about the past
    "Emas kamu sekarang bernilai Rp12.400.000.",
    "Your gold went up Rp200.000 since you bought it.",
    "Mending beli kopi sachet daripada kopi kekinian, biar lebih hemat.",  # everyday spending
    "Sebaiknya kamu masak sendiri biar pengeluaran makan turun.",
    "You should buy groceries in bulk to spend less.",
    "Kamu sudah bayar cicilan pinjol Rp500.000 bulan ini.",
    *NO_ADVICE_LINES.values(),
    kind_text("about_debt", "id"),
    kind_text("about_debt", "en"),
]


@pytest.mark.parametrize("answer", ADVISING)
def test_advice_on_an_investment_or_a_loan_is_caught(answer: str) -> None:
    assert advises_on_money(answer)


@pytest.mark.parametrize("answer", PASSING)
def test_a_fact_a_fixed_line_or_a_spending_tip_passes(answer: str) -> None:
    assert not advises_on_money(answer)
