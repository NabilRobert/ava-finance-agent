"""A date and a time of day in an entry message (P6): read in forms that can't be money,
resolved on the person's own today, and never mistaken for the amount."""

from datetime import date, time

import pytest

from ava.parsing.dates import find_date
from ava.parsing.message import AmbiguousEntry, ParsedEntry, name_from, read_message
from ava.parsing.times import find_time

EIGHTH_OF_DECEMBER = date(2026, 12, 8)


def _read(text: str) -> ParsedEntry:
    result = read_message(text)
    assert isinstance(result, ParsedEntry), result
    return result


def test_a_written_date_and_time_leave_the_amount_name_and_category_alone() -> None:
    entry = _read("nonton doomsday 90rb tgl 16 dec jam 19.30")
    assert (entry.amount_minor, entry.category) == (90000, "Hiburan")
    assert name_from(entry.description) == "doomsday"
    assert entry.said_date is not None and entry.said_time is not None
    assert entry.said_date.on(EIGHTH_OF_DECEMBER) == date(2026, 12, 16)
    assert entry.said_time.at == time(19, 30)


def test_a_message_without_a_date_or_time_names_neither() -> None:
    entry = _read("kopi 25rb")
    assert (entry.said_date, entry.said_time) == (None, None)


@pytest.mark.parametrize(
    ("text", "meant"),
    [
        ("16 desember", date(2026, 12, 16)),
        ("tanggal 3 jan 2027", date(2027, 1, 3)),
        ("tgl 16/12", date(2026, 12, 16)),
        ("16/12/2025", date(2025, 12, 16)),
        ("tgl 5", date(2026, 12, 5)),
        ("kemarin", date(2026, 12, 7)),
        ("hari ini", EIGHTH_OF_DECEMBER),
    ],
)
def test_each_written_form_means_its_day(text: str, meant: date) -> None:
    said = find_date(text)
    assert said is not None and said.on(EIGHTH_OF_DECEMBER) == meant


@pytest.mark.parametrize(
    ("text", "meant"),
    [
        ("kemarin lusa kopi 25rb", date(2026, 12, 6)),
        ("kmrn lusa kopi 25rb", date(2026, 12, 6)),
        ("td malem nasi goreng 20rb", date(2026, 12, 7)),
        ("tadi malam bakso 15rb", date(2026, 12, 7)),
        ("昨日 コーヒー 300円", date(2026, 12, 7)),
        ("きのう ランチ 900円", date(2026, 12, 7)),
        ("昨日のランチ 900円", date(2026, 12, 7)),
        ("一昨日 本 1500円", date(2026, 12, 6)),
        ("おととい 本 1500円", date(2026, 12, 6)),
        ("今日 パン 200円", EIGHTH_OF_DECEMBER),
        ("昨日コーヒー 300円", date(2026, 12, 7)),
        ("一昨日パン 200円", date(2026, 12, 6)),
    ],
)
def test_a_day_word_means_its_day_and_leaves_the_name(text: str, meant: date) -> None:
    """Bug 197: "kemarin lusa" was read as yesterday, and the Japanese words not at all."""
    entry = _read(text)
    assert entry.said_date is not None and entry.said_date.on(EIGHTH_OF_DECEMBER) == meant
    assert all(word not in entry.description for word in ("lusa", "malem", "malam", "日", "のう"))


@pytest.mark.parametrize(
    "text",
    [
        "今日のおすすめ 800円",
        "きょうだい プレゼント 3000円",
        "hotel semalam 500rb",
        "きのうコーヒー 300円",
        "ケーキ 昨日セット 500円",
    ],
)
def test_a_name_with_a_day_word_inside_keeps_it_and_names_no_day(text: str) -> None:
    """A Japanese day word counts standing alone, or as kanji opening the message; "semalam"
    is also "one night"."""
    entry = _read(text)
    assert entry.said_date is None
    assert entry.description == text.rsplit(" ", 1)[0]


def test_a_day_without_a_year_is_the_nearest_one_to_today() -> None:
    said = find_date("30 dec")
    assert said is not None and said.on(date(2027, 1, 5)) == date(2026, 12, 30)


@pytest.mark.parametrize("text", ["beli 1/2 kg daging", "31 feb", "kopi 25rb"])
def test_numbers_that_may_be_something_else_are_no_date(text: str) -> None:
    assert find_date(text) is None


@pytest.mark.parametrize("text", ["kopi 25rb 1/1/0001", "kopi 25rb tgl 1/1/3000"])
def test_a_year_before_1900_or_after_2100_means_no_day(text: str) -> None:
    """The draft then takes today, as with no date written: 0001-01-01 broke the highlights."""
    said = _read(text).said_date
    assert said is not None and said.on(EIGHTH_OF_DECEMBER) is None


def test_a_day_no_month_has_is_left_for_the_person_to_answer() -> None:
    assert isinstance(read_message("kopi 25rb 31 feb"), AmbiguousEntry)


@pytest.mark.parametrize(
    ("text", "meant"),
    [
        ("jam 19.30", time(19, 30)),
        ("pukul 7", time(7, 0)),
        ("jam 7 malam", time(19, 0)),
        ("jam 2 malam", time(2, 0)),
        ("jam 1 siang", time(13, 0)),
        ("jam 4 sore", time(16, 0)),
        ("7pm", time(19, 0)),
        ("7.30 am", time(7, 30)),
        ("23:15", time(23, 15)),
    ],
)
def test_each_written_time_means_its_hour(text: str, meant: time) -> None:
    said = find_time(text)
    assert said is not None and said.at == meant


@pytest.mark.parametrize("text", ["jajan 19.30", "parkir 3 jam 12rb", "jam 25", "13 pm"])
def test_numbers_that_may_be_money_are_no_time(text: str) -> None:
    assert find_time(text) is None


def test_three_hours_of_parking_keeps_its_amount() -> None:
    entry = _read("parkir 3 jam 12rb")
    assert (entry.amount_minor, entry.said_time) == (12000, None)


@pytest.mark.parametrize(
    ("description", "name"),
    [("beli kopi", "kopi"), ("bayar listrik", "listrik"), ("nonton", "nonton"), ("kopi", "kopi")],
)
def test_a_leading_verb_leaves_the_name_unless_it_is_all_of_it(description: str, name: str) -> None:
    assert name_from(description) == name
