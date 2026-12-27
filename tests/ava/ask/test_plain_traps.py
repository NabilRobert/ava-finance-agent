"""D125's trap questions: each is plain but for one word that changes what is asked (a
person, "except", "compared to", "on weekends", "after tax", a currency). An answer that
ignored that word would be a wrong number, so code must hand every one to the agent: the
bar is none taken. Written before reading the phrase lists, as bug 152's check was."""

from datetime import date

import pytest

from ava.ask.plain_reader import Asked, read_plain

TODAY = date(2026, 12, 27)

INDONESIAN = (
    "pengeluaran kopi sama budi bulan ini",
    "pengeluaran bulan ini kecuali sewa",
    "pengeluaran bulan ini dibanding istriku",
    "pengeluaran akhir pekan saja bulan ini",
    "pengeluaran makan bulan ini tanpa gojek",
    "rata-rata pengeluaran bulan ini",
    "pengeluaran bulan ini selain tagihan",
    "pemasukan bulan ini setelah pajak",
    "pengeluaran bulan ini per orang",
    "pengeluaran bulan ini sebelum gajian",
    "berapa pengeluaran suamiku bulan ini",
    "pengeluaran tunai bulan ini",
    "pengeluaran bulan ini dalam dolar",
    "sisa bulan ini kalau bayar cicilan",
)
ENGLISH = (
    "how much did i spend with budi this month",
    "spending this month except rent",
    "spending this month compared to my wife",
    "spending on weekends only this month",
    "food spending this month without delivery",
    "average spending this month",
    "spending this month excluding bills",
    "income this month after tax",
    "spending per day this month",
    "spending this month before payday",
    "how much did my husband spend this month",
    "cash spending this month",
    "spending this month in dollars",
    "what's left this month if i pay rent",
)
JAPANESE = (
    "今月ブディさんと使った支出",
    "今月の支出、家賃以外",
    "今月の支出を妻と比べて",
    "今月の週末だけの支出",
    "今月の食費、デリバリーを除いて",
    "今月の平均支出",
    "今月の支出、請求を除く",
    "今月の税引き後の収入",
    "今月の一日あたりの支出",
    "今月の給料日前の支出",
    "夫の今月の支出はいくら",
    "今月の現金の支出",
    "今月の支出をドルで",
    "家賃を払ったら今月の残りは",
)


@pytest.mark.parametrize("question", [*INDONESIAN, *ENGLISH, *JAPANESE])
def test_a_word_that_changes_the_question_sends_it_to_the_agent(question: str) -> None:
    assert read_plain(question, Asked(TODAY)) is None
