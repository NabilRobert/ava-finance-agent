"""Yosan fills in the entries table the model marks with [[entries]], saving its tokens."""

from datetime import date

import pytest

from ava.ask.answer_tables import MAX_TABLE_ROWS, TableFiller

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.recipe_people import ask, note, pin_clock
from ...support.scripted_model import scripted_model, services_with
from .test_ask import MARCH, _add_entry, _ask  # pyright: ignore[reportPrivateUsage]

FORE = "11111111-1111-4111-8111-111111111111"
KENANGAN = "22222222-2222-4222-8222-222222222222"


def _row(
    entry_id: str, name: str, amount: int, day: str, currency: str = "IDR"
) -> dict[str, object]:
    return {
        "entry_id": entry_id,
        "transaction_name": name,
        "amount_minor": amount,
        "currency": currency,
        "occurred_on": date.fromisoformat(day),
    }


TODAY = date(2026, 12, 7)
ROWS = [
    _row(FORE, "Fore", 38000, "2026-12-03"),
    _row(KENANGAN, "Kopi Kenangan", 32000, "2026-12-05"),
]


def _streamed(filler: TableFiller, pieces: list[str]) -> str:
    return "".join(filler.feed(piece) for piece in pieces) + filler.finish()


def test_the_marker_becomes_one_cited_line_per_entry() -> None:
    shown = _streamed(TableFiller(ROWS, "en", TODAY), ["Two kopi:\n\n[[entries]]"])
    assert shown == (
        "Two kopi:\n\n"
        f"- Fore | 3 Dec | Rp38.000 [entry:{FORE}]\n"
        f"- Kopi Kenangan | 5 Dec | Rp32.000 [entry:{KENANGAN}]"
    )


def test_a_marker_split_across_pieces_is_still_filled_and_never_shown_half_written() -> None:
    filler = TableFiller(ROWS, "en", TODAY)
    first = filler.feed("Two kopi:\n\n[[ent")
    assert "[[" not in first
    assert "- Fore | 3 Dec" in first + filler.feed("ries]]") + filler.finish()


def test_text_without_the_marker_passes_through_unchanged() -> None:
    assert _streamed(
        TableFiller(ROWS, "en", TODAY), ["You spent ", "[a little] ", "this week."]
    ) == ("You spent [a little] this week.")


def test_an_entry_from_another_year_shows_its_year() -> None:
    last_year = [_row(FORE, "Fore", 38000, "2025-12-03")]
    shown = _streamed(TableFiller(last_year, "en", TODAY), ["[[entries]]"])
    assert shown.startswith("- Fore | 3 Dec 2025 | Rp38.000")


def test_an_indonesian_table_writes_indonesian_months() -> None:
    rows = [_row(FORE, "Fore", 38000, "2026-12-03"), _row(KENANGAN, "Kenangan", 1, "2025-08-05")]
    shown = _streamed(TableFiller(rows, "id", TODAY), ["[[entries]]"])
    assert "- Fore | 3 Des | Rp38.000" in shown
    assert "- Kenangan | 5 Agu 2025 | Rp1" in shown


def test_a_japanese_table_keeps_english_months_its_numbers_cant_show() -> None:
    shown = _streamed(TableFiller(ROWS, "ja", TODAY), ["[[entries]]"])
    assert "- Fore | 3 Dec | Rp38.000" in shown


def test_an_entry_two_searches_found_is_listed_once() -> None:
    shown = _streamed(TableFiller([*ROWS, ROWS[0]], "en", TODAY), ["[[entries]]"])
    assert shown.count("Fore") == 1


def test_past_the_row_limit_a_separate_line_says_how_many_more() -> None:
    rows = [
        _row(f"{n:08d}-0000-4000-8000-000000000000", f"e{n}", 1000, "2026-12-01") for n in range(13)
    ]
    shown = _streamed(TableFiller(rows, "en"), ["[[entries]]"])
    assert shown.count("\n- ") == MAX_TABLE_ROWS - 1
    assert shown.endswith("\n\n(+3 more)")


def test_a_yen_entry_is_written_in_yen() -> None:
    shown = _streamed(
        TableFiller([_row(FORE, "ramen", 1200, "2026-12-06", "JPY")], "en"), ["[[entries]]"]
    )
    assert "| ¥1,200 [entry:" in shown


async def test_an_answer_with_the_marker_arrives_filled_in_and_grounded(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    pin_clock(monkeypatch, TODAY)  # the person's own day decides which year goes unwritten
    user_id = await add_person(databases.app)
    entry_id = await _add_entry(databases, user_id)
    model = scripted_model(MARCH, lambda _results: "**Rp350.000** in March.\n\n[[entries]]")
    _, events = await _ask(databases, user_id, services_with(model))
    answer = "".join(str(event.get("text", "")) for event in events if event["type"] == "text")
    assert f"- Internet bill | 12 Mar | Rp350.000 [entry:{entry_id}]" in answer
    assert "[[entries]]" not in answer
    assert (events[-1]["is_grounded"], events[-1]["citations"]) == (True, [str(entry_id)])


@pytest.mark.parametrize(
    ("question", "day"), [("kopi agustus 2025", "5 Agu 2025"), ("coffee august 2025", "5 Aug 2025")]
)
async def test_an_answer_writes_its_entries_days_in_its_own_language(
    databases: Databases, question: str, day: str
) -> None:
    user_id = await add_person(databases.app)
    await note(databases, user_id, (date(2025, 8, 5), "Kopi susu", 25_000, "Makan"))

    answered = await ask(databases, user_id, question)

    assert answered.model_calls == []
    assert f"- Kopi susu | {day} | Rp25.000 [entry:" in answered.text
