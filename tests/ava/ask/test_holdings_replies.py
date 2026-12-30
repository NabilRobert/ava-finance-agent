"""The holdings answers' sentences (D155): pure, from a made-up holdings_worth result."""

import uuid

import pytest

from ava.ask.holdings import HoldingLine, HoldingsWorth
from ava.ask.holdings_reader import HoldingsAsked
from ava.ask.holdings_replies import write_holdings
from ava.ask.router import HoldingWord
from ava.metadata.vocabulary import HoldingKind

DAY = "2026-12-29"


def _line(
    name: str, kind: str, value: int | None, side: str = "owned", own_amount: str = "IDR 1"
) -> HoldingLine:
    return {
        "holding_id": str(uuid.uuid5(uuid.NAMESPACE_URL, name)),
        "name": name,
        "kind": kind,
        "side": side,
        "own_amount": own_amount,
        "value": value,
        "price_per_unit": None,
        "price_time": None,
        "marks": ["belum ada harga"] if value is None else [],
    }


def _worth(*lines: HoldingLine) -> HoldingsWorth:
    owned = sum(line["value"] or 0 for line in lines if line["side"] == "owned")
    owed = sum(line["value"] or 0 for line in lines if line["side"] == "owed")
    valued = [line for line in lines if line["side"] == "owned" and line["value"]]
    biggest = max(valued, key=lambda line: line["value"] or 0) if valued else None
    return {
        "status": "ok",
        "day": DAY,
        "home_currency": "IDR",
        "owned": owned,
        "owed": owed,
        "net_worth": owned - owed,
        "holdings_without_a_price": sum(1 for line in lines if line["value"] is None),
        "biggest_owned_holding_id": biggest["holding_id"] if biggest else None,
        "lines": list(lines),
    }


GOLD = _line("Emas Antam", "gold", 25_000_000)
MORE_GOLD = _line("Emas UBS", "gold", 5_000_000)
LOAN = _line("Pinjaman KTA", "loan", 40_000_000, side="owed")


def test_net_worth_below_zero_says_short_by_and_never_a_minus() -> None:
    answer = write_holdings(HoldingsAsked("net_worth"), _worth(GOLD, LOAN), "id")

    assert answer is not None
    assert answer.startswith("Kekayaan bersih per 29 Desember 2026: kurang Rp15.000.000.")
    assert "-" not in answer.split("\n")[0]


def test_two_holdings_of_one_kind_are_listed_with_their_sum() -> None:
    gold = HoldingsAsked("value", HoldingWord("emas", HoldingKind.GOLD))

    answer = write_holdings(gold, _worth(GOLD, MORE_GOLD, LOAN), "id")

    assert answer is not None
    assert answer.startswith("Emas kamu per 29 Desember 2026:")
    assert "Emas Antam" in answer and "Emas UBS" in answer and "Pinjaman" not in answer
    assert answer.endswith("Jumlahnya: Rp30.000.000.")


def test_a_list_marks_what_is_owed_and_gives_both_totals() -> None:
    answer = write_holdings(HoldingsAsked("list"), _worth(GOLD, LOAN), "en")

    assert answer is not None
    assert "- Pinjaman KTA: Rp40.000.000 (owed) [holding:" in answer  # no "IDR …" beside it
    assert answer.endswith("Owned in all Rp25.000.000, owed in all Rp40.000.000.")


def test_nothing_held_is_said_in_words() -> None:
    answer = write_holdings(HoldingsAsked("list"), _worth(), "id")

    assert answer == "Belum ada aset atau utang yang dicatat per 29 Desember 2026."


def test_nothing_owed_is_said_in_words_never_rp0() -> None:
    answer = write_holdings(HoldingsAsked("owed"), _worth(GOLD), "en")

    assert answer == "Nothing owed is noted as of 29 December 2026."


def test_the_biggest_says_how_many_unpriced_holdings_it_could_not_rank() -> None:
    unpriced = _line("Rumah", "property", None)

    answer = write_holdings(HoldingsAsked("biggest"), _worth(GOLD, unpriced), "en")

    assert answer is not None
    assert "Emas Antam" in answer and "Rumah" not in answer
    assert answer.endswith("Not counted, with no price yet: 1.")


def test_a_holding_named_that_isn_t_held_is_left_to_the_model() -> None:
    silver = HoldingsAsked("value", HoldingWord("perak", HoldingKind.SILVER))

    assert write_holdings(silver, _worth(GOLD), "id") is None


def test_a_debt_named_after_a_holding_is_not_added_to_it() -> None:
    """Bug 208: "Pinjaman emas" is owed; "berapa emasku" is what is owned."""
    gold_loan = _line("Pinjaman emas", "loan", 10_000_000, side="owed")
    gold = HoldingsAsked("value", HoldingWord("emas", HoldingKind.GOLD))

    answer = write_holdings(gold, _worth(GOLD, gold_loan), "id")

    assert answer is not None
    assert "Pinjaman" not in answer
    assert "Rp25.000.000" in answer and "Rp35.000.000" not in answer


@pytest.mark.parametrize(("word", "language"), [("dolar", "id"), ("dollars", "en")])
def test_dollars_asked_for_count_only_us_dollars(word: str, language: str) -> None:
    """Bug 209: "my dollars" kept every foreign currency, yen and euros too."""
    dollars = _line("Tabungan luar", "foreign_currency", 8_000_000, own_amount="USD 500.00")
    yen = _line("Uang jalan", "foreign_currency", 1_000_000, own_amount="JPY 10000")
    asked = HoldingsAsked("value", HoldingWord(word, HoldingKind.FOREIGN_CURRENCY))

    answer = write_holdings(asked, _worth(dollars, yen), language)

    assert answer is not None
    assert "Tabungan luar" in answer and "Uang jalan" not in answer


def test_a_holding_named_after_the_currency_but_in_another_counts_for_neither() -> None:
    """Bug 209, continued: "Dolar Singapura" holds SGD, so "dolar" (USD) leaves it out."""
    dollars = _line("Tabungan dolar", "foreign_currency", 8_000_000, own_amount="USD 500.00")
    singapore = _line("Dolar Singapura", "foreign_currency", 1_200_000, own_amount="SGD 100")
    asked = HoldingsAsked("value", HoldingWord("dolar", HoldingKind.FOREIGN_CURRENCY))

    answer = write_holdings(asked, _worth(dollars, singapore), "id")

    assert answer is not None
    assert "Tabungan dolar" in answer and "Singapura" not in answer
    assert "Jumlahnya" not in answer
