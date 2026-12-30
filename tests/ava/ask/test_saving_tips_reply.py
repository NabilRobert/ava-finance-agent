"""The saving tips' answer as code writes it (D156 part 2, ask/saving_tips_reply.py): up to
three categories that can be cut, biggest first, each with its amount and its own line; needs
never numbered; Lainnya said, not cut; each currency apart. Every figure is made up."""

import re
import tomllib
from collections.abc import Mapping, Sequence

import pytest

from ava.ask.saving_tips_reply import TEXTS, WORDS, LinePicker, Spending, write_tips
from ava.parsing.keywords import SPENDING_CATEGORIES

CUTTABLE = ("Makan", "Transport", "Belanja", "Hiburan")
DAY = 739_000  # a day's ordinal; any number does


def _tips(
    totals: Mapping[str, int],
    language: str = "id",
    other_names: Sequence[str] = (),
    shown_before: str = "",
) -> str:
    spending = Spending({"IDR": totals}, {"IDR": other_names}, is_last_month=False)
    return write_tips(spending, language, LinePicker(DAY, shown_before))


def _numbered(answer: str) -> list[str]:
    return [line for line in answer.splitlines() if re.match(r"\d+\. ", line)]


def test_the_three_biggest_that_can_be_cut_are_numbered_biggest_first() -> None:
    totals = {"Makan": 900_000, "Belanja": 500_000, "Hiburan": 300_000, "Transport": 100_000}

    numbered = _numbered(_tips(totals))

    assert [line.split(",")[0] for line in numbered] == ["1. Makan", "2. Belanja", "3. Hiburan"]
    assert numbered[0].startswith("1. Makan, Rp900.000. ")


def test_a_need_that_is_biggest_gets_one_line_above_the_list_and_no_number() -> None:
    answer = _tips({"Tagihan": 2_000_000, "Makan": 700_000, "Kesehatan": 400_000})

    need_line, numbered_list = answer.split("\n\n")
    assert need_line == "Yang paling besar Tagihan, Rp2.000.000, tapi itu kebutuhan."
    assert numbered_list.startswith("Yang bisa dikurangi bulan ini:\n1. Makan")
    assert [line.split(",")[0] for line in _numbered(answer)] == ["1. Makan"]
    assert "Kesehatan" not in answer


def test_fewer_than_three_lists_only_those() -> None:
    assert len(_numbered(_tips({"Makan": 200_000, "Tagihan": 100_000}))) == 1


def test_only_needs_says_so_plainly() -> None:
    answer = _tips({"Tagihan": 800_000, "Sewa Kos": 1_500_000})

    assert TEXTS["id"].only_needs.format(period="bulan ini") in answer
    assert _numbered(answer) == []


def test_lainnya_says_what_is_in_it_and_is_never_numbered() -> None:
    answer = _tips({"Lainnya": 600_000, "Makan": 400_000}, other_names=["Parkir", "Fotokopi"])

    assert answer.endswith("\n\nLainnya, Rp600.000, isinya Parkir, Fotokopi.")
    assert [line.split(",")[0] for line in _numbered(answer)] == ["1. Makan"]


def test_an_own_category_gets_its_own_line_with_its_amount() -> None:
    assert _numbered(_tips({"Kopi": 250_000})) == ["1. Kopi, Rp250.000. Coba kurangi Kopi dulu."]


@pytest.mark.parametrize("need", ["Sewa Kos", "Cicilan Motor", "Zakat", "Kiriman Orang Tua", "SPP"])
def test_an_own_category_named_as_a_need_is_never_numbered(need: str) -> None:
    assert _numbered(_tips({need: 900_000, "Makan": 100_000}))[0].startswith("1. Makan")


def test_each_currency_is_its_own_list_with_its_own_three() -> None:
    spending = Spending(
        {"JPY": {"Makan": 9_000}, "IDR": {"Makan": 50_000, "Hiburan": 20_000}},
        {},
        is_last_month=False,
    )

    answer = write_tips(spending, "id", LinePicker(DAY, ""))

    rupiah, yen = answer.split("\n\nYen:\n")
    assert rupiah.startswith("Rupiah:\n")
    assert "2. Hiburan, Rp20.000." in rupiah and yen.splitlines()[1].startswith("1. Makan, ¥9,000.")


def test_the_same_category_in_two_currencies_reads_two_different_lines() -> None:
    spending = Spending({"IDR": {"Makan": 50_000}, "JPY": {"Makan": 900}}, {}, False)

    first, second = _numbered(write_tips(spending, "id", LinePicker(DAY, "")))

    assert first.split(". ", 2)[2] != second.split(". ", 2)[2]


@pytest.mark.parametrize("day", range(DAY, DAY + 3))
def test_an_answer_is_never_the_same_as_the_one_shown_just_before(day: int) -> None:
    totals = {"Makan": 900_000, "Belanja": 500_000, "Hiburan": 300_000}
    spending = Spending({"IDR": totals}, {}, False)
    before = write_tips(spending, "id", LinePicker(day, ""))

    again = write_tips(spending, "id", LinePicker(day, before))

    assert again != before


def test_last_month_is_said_when_it_is_used() -> None:
    answer = write_tips(Spending({"IDR": {"Makan": 1}}, {}, True), "en", LinePicker(DAY, ""))

    assert answer.startswith(TEXTS["en"].uses_last_month)
    assert "What you could cut back on last month:" in answer


def test_nothing_noted_says_so() -> None:
    assert write_tips(Spending({}, {}, False), "id", LinePicker(DAY, "")) == (
        TEXTS["id"].nothing_noted
    )


@pytest.mark.parametrize("language", ["id", "en"])
def test_every_built_in_category_that_can_be_cut_has_three_lines(language: str) -> None:
    lines = TEXTS[language].cut_lines

    assert set(lines) == set(CUTTABLE) <= set(SPENDING_CATEGORIES)
    assert all(len(set(lines[category])) >= 3 for category in CUTTABLE)


@pytest.mark.parametrize("language", ["id", "en"])
def test_no_two_lines_read_alike(language: str) -> None:
    every_line = [line for lines in TEXTS[language].cut_lines.values() for line in lines]

    assert len(set(every_line)) == len(every_line)


def test_no_text_holds_a_figure_or_calls_anyone_wasteful() -> None:
    written = (WORDS / "lines.toml").read_text()

    assert tomllib.loads(written)  # reads as TOML
    texts = [line for line in written.splitlines() if not line.startswith("#")]
    assert not any(re.search(r"\d", line) for line in texts)
    assert not re.search(r"boros|wasteful|hemat \d", written.casefold())
