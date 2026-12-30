"""Writing a comparison (D155), pure: nothing noted in a period is not Rp0, so a currency
only one period holds gets no difference, and two empty periods are never "sama"."""

from dataclasses import replace
from datetime import date

from ava.ask.plain_periods import Period
from ava.ask.recipes.compared import differences, write_comparison
from ava.ask.recipes.reading import Reading
from ava.entries.search import EntrySearch
from ava.metadata.vocabulary import EntryDirection

DECEMBER = Period(date(2026, 12, 1), date(2026, 12, 15))
NOVEMBER = Period(date(2026, 11, 1), date(2026, 11, 15))
READING = Reading(
    "compare", EntryDirection.SPENDING, DECEMBER, compared_with=NOVEMBER, is_same_days=True
)


def _found(**per_currency: int) -> EntrySearch:
    totals = {EntryDirection.SPENDING.value: per_currency} if per_currency else {}
    return EntrySearch(rows=[], totals=totals, entry_count=len(per_currency))


def _written(first: EntrySearch, second: EntrySearch, language: str = "id") -> str:
    return write_comparison(READING, first, second, "kopi", language)


def test_nothing_noted_before_gives_no_difference() -> None:
    whole = replace(READING, is_same_days=False)

    text = write_comparison(whole, _found(IDR=220_000), _found(), "kopi", "id")

    assert text.endswith(": belum ada yang dicatat. Jadi belum ada yang bisa dibandingkan.")
    assert "lebih banyak" not in text
    assert differences(READING, _found(IDR=220_000), _found()) == {}


def test_nothing_on_the_same_days_before_names_those_dates() -> None:
    text = _written(_found(IDR=220_000), _found())

    assert text.endswith(
        "Pada 1\u201315 November 2026 belum ada yang dicatat, jadi belum ada pembanding untuk "
        "tanggal yang sama."
    )  # the rest of November may hold entries: never "nothing to compare" alone


def test_nothing_noted_now_on_the_same_days_names_those_dates() -> None:
    text = _written(_found(), _found(IDR=50_000), "en")

    assert text.endswith(
        "Nothing was noted on 1\u201315 December 2026, so there is nothing to compare the same "
        "days with yet."
    )
    assert "less" not in text


def test_two_empty_periods_are_never_the_same() -> None:
    text = _written(_found(), _found())

    assert text.count("belum ada yang dicatat") == 2
    assert "sama" not in text.replace("hari yang sama", "")
    assert text.endswith("Jadi belum ada yang bisa dibandingkan.")


def test_a_currency_only_one_period_holds_is_said_to_have_nothing_to_compare() -> None:
    text = _written(_found(IDR=80_000, JPY=3_000), _found(IDR=50_000))

    assert "Jadi 1\u201315 Desember 2026: Rp30.000 lebih banyak." in text
    assert text.endswith("Untuk \u00a5, belum ada pembanding.")
    assert differences(READING, _found(IDR=80_000, JPY=3_000), _found(IDR=50_000)) == {
        "IDR": 30_000
    }


def test_equal_totals_are_the_same() -> None:
    assert _written(_found(IDR=50_000), _found(IDR=50_000)).endswith(": sama.")
