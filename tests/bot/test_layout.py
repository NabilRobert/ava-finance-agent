"""How the bot lays out its cards and notices, checked as the HTML Telegram would draw."""

import time
from datetime import UTC, date, datetime
from itertools import pairwise

import pytest
from aiogram.utils.formatting import Text

from bot import layout
from bot.agreement import with_bold_heading
from bot.cell import BLOCK_WIDTH, width, wrapped
from bot.frozen import InChat
from bot.lines import Lines
from bot.lines_en import EN
from bot.lines_id import ID
from bot.lines_ja import JA
from bot.replies import LINES

from ..support.bot_clock import pin_bot_clock, pin_bot_today

TODAY = date(2026, 12, 6)
# Cards show the day relative to the real today, so their tests build the label the same way.
DAY = date.today().isoformat()
SHORT_DAY = layout.short_day(DAY, EN)


def _draft(**changes: object) -> dict[str, object]:
    draft: dict[str, object] = {
        "draft_id": "d1",
        "transaction_name": "kopi",
        "amount_minor": 35000,
        "currency": "IDR",  # Ava always sends one; cards never guess it
        "direction": "spending",
        "category": "Makan",
        "occurred_on": DAY,
    }
    return {**draft, **changes}


def _lines_of(card: Text) -> list[str]:
    return card.as_kwargs()["text"].split("\n")


def test_a_draft_card_asks_in_bold_then_shows_the_entry_in_the_box() -> None:
    card = layout.draft_card(_draft(), EN)
    assert card.as_html().startswith("<b>Save it?</b>\n<pre>kopi ")
    heading, _, kind = _lines_of(card)
    assert heading == "Save it?"
    assert kind.startswith("Spent · Makan")


def test_a_card_has_name_date_and_amount_on_one_line_with_no_header() -> None:
    row = _lines_of(layout.draft_card(_draft(), EN))[1]
    assert row.split() == ["kopi", *SHORT_DAY.split(), "Rp35.000"]
    assert len(row) == BLOCK_WIDTH  # the amount on the right edge


def test_a_day_in_another_year_shows_its_year_on_the_card() -> None:
    row = _lines_of(layout.draft_card(_draft(occurred_on="2025-11-28"), EN))[1]
    assert " 28 Nov 2025 " in row


def test_an_income_draft_says_income() -> None:
    kind = _lines_of(layout.draft_card(_draft(direction="income", category="Gaji"), EN))[-1]
    assert kind.startswith("Income · Gaji ")


def test_an_unclear_amount_asks_which_with_the_name_in_bold() -> None:
    card = layout.draft_card(_draft(amount_minor=None), EN)
    assert card.as_html() == "<b>kopi</b>: which amount did you mean?"


def test_a_saved_card_keeps_the_same_box_under_its_heading() -> None:
    draft_box = _lines_of(layout.draft_card(_draft(), EN))[1:]
    saved = layout.saved_card(_draft(), has_photo=False, lines=EN)
    assert saved.as_html().startswith("✅ <b>Saved</b>\n<pre>")
    assert _lines_of(saved)[1:] == draft_box


def test_a_long_name_wraps_in_its_column_with_the_date_and_amount_on_the_first_line() -> None:
    long_name = " ".join(["Makan siang di restoran padang sederhana"] * 2)
    card = layout.saved_card(_draft(transaction_name=long_name), False, EN)
    name_lines = _lines_of(card)[1:-1]
    assert name_lines[0].startswith("Makan siang") and name_lines[0].endswith(" Rp35.000")
    assert not name_lines[1].startswith(" ")  # the rest of the name, under its column
    words = " ".join(name_lines).replace("Rp35.000", "").replace(SHORT_DAY, "").split()
    assert " ".join(words) == long_name


def test_a_saved_card_says_when_the_photo_came_with_it() -> None:
    card = layout.saved_card(_draft(), has_photo=True, lines=EN)
    assert card.as_html().startswith("✅ <b>Saved with the photo</b>\n")


def test_an_entry_already_saved_elsewhere_shows_what_was_saved() -> None:
    gone = {"status": "draft_not_found", "outcome": "saved", "entry": _draft()}
    assert (
        layout.gone_card(gone, EN, InChat("en", "telegram"))
        .as_html()
        .startswith("<b>Already saved</b>\n<pre>kopi ")
    )


def test_a_dropped_draft_card_keeps_its_box_under_not_saved() -> None:
    card = layout.draft_card(_draft(confirm_currency=True), EN)
    dropped = layout.not_saved_card(card.as_kwargs()["text"], EN)
    assert dropped.as_html().startswith("<b>Not saved</b>\n<pre>kopi ")
    assert _lines_of(dropped)[1:] == _lines_of(card)[2:]  # the rupiah note is left out


def test_a_dropped_card_that_was_not_a_full_draft_says_only_not_saved() -> None:
    card = layout.draft_card(_draft(amount_minor=None), EN).as_kwargs()["text"]
    assert layout.not_saved_card(card, EN).as_html() == "<b>Not saved</b>"


def test_a_name_that_looks_like_html_is_shown_as_written() -> None:
    card = layout.draft_card(_draft(transaction_name="A&W <b>"), EN)
    assert _lines_of(card)[1].startswith("A&W <b> ")


def test_a_day_this_year_has_no_year_and_an_earlier_one_does() -> None:
    assert layout.day_label("2026-12-06", EN, TODAY) == "Sun 6 Dec"
    assert layout.day_label("2025-01-31", EN, TODAY) == "Fri 31 Jan 2025"


@pytest.mark.parametrize(
    ("moment", "last_day_of_2026", "first_day_of_2027"),
    [
        (datetime(2026, 12, 31, 16, 59, tzinfo=UTC), "31 Dec", "1 Jan 2027"),  # 23:59 in Jakarta
        (datetime(2026, 12, 31, 17, 0, tzinfo=UTC), "31 Dec 2026", "1 Jan"),  # midnight there
    ],
)
def test_the_year_changes_at_midnight_in_jakarta_not_on_the_server(
    monkeypatch: pytest.MonkeyPatch,
    moment: datetime,
    last_day_of_2026: str,
    first_day_of_2027: str,
) -> None:
    pin_bot_clock(monkeypatch, moment)
    for day, shown in (("2026-12-31", last_day_of_2026), ("2027-01-01", first_day_of_2027)):
        card_row = _lines_of(layout.draft_card(_draft(occurred_on=day), EN))[1]
        assert card_row.split() == ["kopi", *shown.split(), "Rp35.000"]
        assert layout.day_label(day, EN).endswith(f" {shown}")


def test_a_day_reads_in_indonesian_and_japanese_order() -> None:
    assert layout.day_label("2026-12-06", ID, TODAY) == "Min, 6 Des"
    assert layout.day_label("2026-12-06", JA, TODAY) == "12月6日(日)"


def test_the_welcome_starts_with_a_bold_greeting() -> None:
    assert layout.welcome(EN).as_html().startswith("<b>Hi, I'm Yosan.</b>\nWrite what")


def test_help_puts_each_command_on_its_own_line() -> None:
    lines = layout.help_message(EN).as_kwargs()["text"].split("\n")
    assert lines[2:] == [f"/{name} — {text}" for name, text in EN.commands]


def test_the_delete_question_is_bold_above_the_undo_note() -> None:
    assert layout.delete_question(EN, keeps_payments=False).as_html() == (
        "<b>Delete everything Yosan keeps about you?</b>\nYou can undo it for 3 days."
    )


@pytest.mark.parametrize("lines", LINES.values(), ids=LINES)
def test_the_delete_question_tells_a_payer_the_record_stays(lines: Lines) -> None:
    plain = layout.delete_question(lines, keeps_payments=False).as_kwargs()["text"]
    told = layout.delete_question(lines, keeps_payments=True).as_kwargs()["text"]
    assert told == f"{plain}\n{lines.delete_keeps_payments}"
    assert "10" in lines.delete_keeps_payments


def test_a_pending_deletion_names_the_day_in_bold(monkeypatch: pytest.MonkeyPatch) -> None:
    pin_bot_today(monkeypatch, TODAY)
    notice = layout.deletion_pending("2026-12-09T10:00:00+00:00", EN).as_html()
    assert "deleted after <b>Wed 9 Dec</b>.\nSend /undo" in notice


def test_the_terms_summary_has_its_first_line_in_bold() -> None:
    assert with_bold_heading("Please accept:\n• one").as_html() == "<b>Please accept:</b>\n• one"


def test_a_yen_card_shows_yen_and_a_rupiah_reading_is_noted_in_italics() -> None:
    row = _lines_of(layout.draft_card(_draft(amount_minor=1200, currency="JPY"), EN))[1]
    assert row.endswith("¥1,200")
    noted = layout.draft_card(_draft(confirm_currency=True), EN).as_html()
    assert noted.startswith(f"<b>Save it?</b>\n<i>{EN.implied_rupiah}</i>\n<pre>")


def test_a_saved_card_shows_the_time_it_was_saved_in_the_persons_own_time() -> None:
    card = layout.saved_card(_draft(saved_at="2026-12-06T14:32:05+07:00"), False, EN)
    assert card.as_html().startswith("✅ <b>Saved</b> · 14:32\n<pre>kopi ")


def test_a_long_unspaced_japanese_paragraph_wraps_in_a_moment_within_the_box() -> None:
    # Japanese has no spaces, so a long answer is one "word" split line by line. Each split
    # used to start from the whole remaining text: 2,000 characters took 5 s, 5,000 a minute,
    # with the bot's event loop blocked meanwhile.
    paragraph = "今月のコーヒー代は3万5千円で、先月より少し多いです。" * 400  # 10,800 characters
    started = time.perf_counter()
    lines = wrapped(paragraph, BLOCK_WIDTH)
    assert time.perf_counter() - started < 1.0
    assert "".join(lines) == paragraph
    assert all(width(line) <= BLOCK_WIDTH for line in lines)
    assert all(width(line + next_line[0]) > BLOCK_WIDTH for line, next_line in pairwise(lines))
