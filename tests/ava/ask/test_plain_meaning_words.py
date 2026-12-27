"""Bug 156: every word known, but one of them changes what is asked. "How much can I spend"
asks a plan, "until last month" a span, "was I paid" income, "berapa uangku" what is owned,
"sisa bayar" what is still to pay, "habis gajian" after payday. Code must hand every one to
the agent: a code-written answer that ignored the word would be a wrong number. Written
before the fix, by trying every filler, how-much word and measure in a sentence of known
words; the bar is none taken."""

from datetime import date

import pytest

from ava.ask.plain_periods import Period
from ava.ask.plain_reader import Asked, read_plain
from ava.metadata.vocabulary import EntryDirection

TODAY = date(2026, 12, 27)  # a Sunday
THIS_MONTH = Period(date(2026, 12, 1), TODAY)
LAST_MONTH = Period(date(2026, 11, 1), date(2026, 11, 30))
MAY = Period(date(2026, 5, 1), date(2026, 5, 31))
SPENDING, INCOME = EntryDirection.SPENDING, EntryDirection.INCOME

ENGLISH = (
    "how much can i spend this month",
    "how much could i spend on food this month",
    "can i pay my bills this month",
    "how much may i spend",
    "what did i spend until last month",
    "spending up to november",
    "was i paid this month",
    "have i been paid this month",
    "how much was i paid last month",
    "how much do i have this month",
    "how much money do i have in december",
    "how much did you spend this month",
    "how much money this month",
    "my pay this month",
    "how much pay did i earn this month",
    "total categories this month",
    "spent salary this month",
    "earned on food this month",
    "what's left of my income this month",
    "net income this month",
    "remaining bills this month",
    "how much is left to pay this month",
    "spending until today last month",
    "income until november",
    "how much could i earn this month",
    "how much money is left on food this month",
)
INDONESIAN = (
    "berapa aku mau bayar bulan ini",
    "pengeluaran sampai bulan lalu",
    "pengeluaran dari november",
    "berapa habis gajian bulan ini",
    "sisa bayar bulan ini",
    "ada berapa pengeluaran bulan ini",
    "berapa banyak pengeluaran bulan ini",
    "jumlah kategori bulan ini",
    "berapa uangku bulan ini",
    "berapa duit aku bulan ini",
    "masih bayar berapa bulan ini",
    "pemasukan masuk kategori makan bulan ini",
    "pengeluaran gaji bulan ini",
    "sisa pemasukan bulan ini",
    "pengeluaran bulan lalu sampai hari ini",
    "pemasukan dari bulan lalu",
    "berapa aku mau habisin bulan ini",
    "total kategori bulan ini",
    "pengeluaran sampai november",
    "masih sisa bayar bulan ini",
)
JAPANESE = (
    "先月までの支出",
    "11月までの支出はいくら",
    "今月あといくら使った",
    "今月残りの支出",
    "今月のお金はいくら",
    "今月の支出を円で",
    "今月いくら支払いします",
    "今月の給料に使った支出",
    "今月の食費に入った収入",
    "今月の収入の残り",
    "去年までの支出",
    "今月まで使ったお金",
    "先月までの収入はいくら",
    "今年の残りの支出",
)


@pytest.mark.parametrize("question", [*ENGLISH, *INDONESIAN, *JAPANESE])
def test_a_known_word_that_changes_the_question_sends_it_to_the_agent(question: str) -> None:
    assert read_plain(question, Asked(TODAY)) is None


@pytest.mark.parametrize(
    ("question", "shape", "period", "direction", "category"),
    [
        ("今月あといくら", "left", THIS_MONTH, None, None),  # あと asks what is left
        ("今月のお金の残り", "left", THIS_MONTH, None, None),
        ("what was left last month", "left", LAST_MONTH, None, None),
        ("can you tell me my spending this month", "total", THIS_MONTH, SPENDING, None),
        ("how much have i spent this month", "total", THIS_MONTH, SPENDING, None),
        ("what were my earnings last month", "total", LAST_MONTH, INCOME, None),
        ("what did i pay for bills this month", "category", THIS_MONTH, SPENDING, "Tagihan"),
        ("spending in may", "total", MAY, SPENDING, None),
        ("berapa uang makan bulan ini", "category", THIS_MONTH, None, "Makan"),
        ("mau tau pengeluaran bulan ini", "total", THIS_MONTH, SPENDING, None),
        ("pemasukan gaji bulan ini", "category", THIS_MONTH, INCOME, "Gaji"),
    ],
)
def test_the_safe_uses_of_those_words_are_still_read(
    question: str,
    shape: str,
    period: Period,
    direction: EntryDirection | None,
    category: str | None,
) -> None:
    read_as = read_plain(question, Asked(TODAY))
    assert read_as is not None
    assert (read_as.shape, read_as.period, read_as.direction, read_as.category) == (
        shape,
        period,
        direction,
        category,
    )


def test_an_own_income_category_takes_no_spending_word() -> None:
    asked = Asked(TODAY, ("Bonus",), own_income_categories=("Bonus",))
    assert read_plain("pengeluaran bonus bulan ini", asked) is None
    assert read_plain("pemasukan bonus bulan ini", asked) is not None
