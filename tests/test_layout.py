"""How the bot lays out its cards and notices, checked as the HTML Telegram would draw."""

from datetime import date
from typing import Any

from bot import layout
from bot.agreement import with_bold_heading
from bot.cell import padded, two_sides
from bot.lines_en import EN
from bot.lines_id import ID
from bot.lines_ja import JA

TODAY = date(2026, 12, 6)
# Cards show the day relative to the real today, so their tests build the label the same way.
DAY = date.today().isoformat()
SHOWN_DAY = layout.day_label(DAY, EN)
DETAILS = two_sides("Spent · Makan", SHOWN_DAY)[0]  # the day on the box's right edge


def _draft(**changes: Any) -> dict[str, Any]:
    draft: dict[str, Any] = {
        "draft_id": "d1",
        "transaction_name": "kopi",
        "amount_minor": 35000,
        "direction": "spending",
        "category": "Makan",
        "occurred_on": DAY,
    }
    return {**draft, **changes}


def test_a_draft_card_is_a_bold_first_line_then_its_details_in_the_box() -> None:
    assert layout.draft_card(_draft(), EN).as_html() == (
        f"<b>kopi</b> · Rp35.000\n<pre>{DETAILS}</pre>Save it?"
    )


def test_the_day_sits_on_the_right_edge_of_the_box() -> None:
    assert DETAILS.endswith(SHOWN_DAY)
    assert DETAILS == padded(DETAILS)


def test_an_income_draft_says_income() -> None:
    card = layout.draft_card(_draft(direction="income", category="Gaji"), EN).as_html()
    assert "<pre>Income · Gaji " in card


def test_an_unclear_amount_asks_which_with_the_name_in_bold() -> None:
    card = layout.draft_card(_draft(amount_minor=None), EN)
    assert card.as_html() == "<b>kopi</b>: which amount did you mean?"


def test_a_saved_card_keeps_the_whole_entry_in_the_box_under_its_heading() -> None:
    name_line = two_sides("kopi", "Rp35.000")[0]
    assert layout.saved_card(_draft(), has_photo=False, lines=EN).as_html() == (
        f"✅ <b>Saved</b>\n<pre>{name_line}\n{DETAILS}</pre>"
    )


def test_a_long_name_wraps_in_its_column_with_the_amount_on_the_first_line() -> None:
    long_name = " ".join(["Makan siang di restoran padang sederhana"] * 2)
    card = layout.saved_card(_draft(transaction_name=long_name), False, EN).as_kwargs()["text"]
    name_lines = card.split("\n")[1:-1]
    assert name_lines[0].startswith("Makan siang") and name_lines[0].endswith(" Rp35.000")
    assert not name_lines[1].startswith(" ")  # the rest of the name, under its column
    assert " ".join(" ".join(name_lines).replace("Rp35.000", "").split()) == long_name


def test_a_saved_card_says_when_the_photo_came_with_it() -> None:
    card = layout.saved_card(_draft(), has_photo=True, lines=EN)
    assert card.as_html().startswith("✅ <b>Saved with the photo</b>\n")


def test_an_entry_already_saved_elsewhere_shows_what_was_saved() -> None:
    gone = {"status": "draft_not_found", "outcome": "saved", "entry": _draft()}
    assert layout.gone_card(gone, EN).as_html().startswith("<b>Already saved</b>\n<pre>kopi ")


def test_a_dropped_draft_card_is_struck_through_under_not_saved() -> None:
    card = layout.draft_card(_draft(), EN).as_kwargs()["text"]
    assert layout.not_saved_card(card, EN).as_html() == "<b>Not saved</b>\n<s>kopi · Rp35.000</s>"


def test_a_dropped_card_that_was_not_a_full_draft_says_only_not_saved() -> None:
    card = layout.draft_card(_draft(amount_minor=None), EN).as_kwargs()["text"]
    assert layout.not_saved_card(card, EN).as_html() == "<b>Not saved</b>"


def test_a_name_that_looks_like_html_is_shown_as_written() -> None:
    card = layout.draft_card(_draft(transaction_name="A&W <b>"), EN)
    assert card.as_kwargs()["text"].startswith("A&W <b> · Rp35.000")


def test_a_day_this_year_has_no_year_and_an_earlier_one_does() -> None:
    assert layout.day_label("2026-12-06", EN, TODAY) == "Sun 6 Dec"
    assert layout.day_label("2025-01-31", EN, TODAY) == "Fri 31 Jan 2025"


def test_a_day_reads_in_indonesian_and_japanese_order() -> None:
    assert layout.day_label("2026-12-06", ID, TODAY) == "Min, 6 Des"
    assert layout.day_label("2026-12-06", JA, TODAY) == "12月6日(日)"


def test_the_welcome_starts_with_a_bold_greeting() -> None:
    assert layout.welcome(EN).as_html().startswith("<b>Hi, I'm Yosan.</b>\nWrite what")


def test_help_puts_each_command_on_its_own_line() -> None:
    lines = layout.help_message(EN).as_kwargs()["text"].split("\n")
    assert lines[2:] == [f"/{name} — {text}" for name, text in EN.commands]


def test_the_delete_question_is_bold_above_the_undo_note() -> None:
    assert layout.delete_question(EN).as_html() == (
        "<b>Delete everything Yosan keeps about you?</b>\nYou can undo it for 3 days."
    )


def test_a_pending_deletion_names_the_day_in_bold() -> None:
    notice = layout.deletion_pending("2026-12-09T10:00:00+00:00", EN).as_html()
    assert "deleted after <b>Wed 9 Dec</b>.\nSend /undo" in notice


def test_the_terms_summary_has_its_first_line_in_bold() -> None:
    assert with_bold_heading("Please accept:\n• one").as_html() == "<b>Please accept:</b>\n• one"


def test_a_yen_card_shows_yen_and_a_rupiah_reading_is_noted_in_italics() -> None:
    assert (
        layout.draft_card(_draft(amount_minor=1200, currency="JPY"), EN)
        .as_html()
        .startswith("<b>kopi</b> · ¥1,200\n")
    )
    noted = layout.draft_card(_draft(confirm_currency=True), EN).as_html()
    assert noted.endswith(f"</pre><i>{EN.implied_rupiah}</i>\nSave it?")


def test_a_saved_card_shows_the_time_it_was_saved_in_the_persons_own_time() -> None:
    card = layout.saved_card(_draft(saved_at="2026-12-06T14:32:05+07:00"), False, EN)
    assert card.as_html().startswith("✅ <b>Saved</b> · 14:32\n<pre>kopi ")
