"""Reading the message after "ubah" (D109): which of a draft's name, amount and category it
changes, by field number, a bare amount, or a correction split by its amount. Pure."""

from typing import Final

import pytest

from ava.parsing.amount import Currency
from ava.request.fields import MAX_ENTRY_NAME_CHARS
from ava_client import DraftChanges
from whatsapp.chat_state import EDIT_QUESTION_SECONDS, ChatState, DraftEditing, OpenDraft
from whatsapp.edit_reading import EditProblem, EditReading, is_quick_fix, read_edit

CATEGORIES: Final = ("Makan", "Transport", "Belanja", "Business Expense", "Lainnya")


def _read(text: str) -> EditReading | EditProblem:
    return read_edit(text, Currency.IDR, CATEGORIES)


@pytest.mark.parametrize(
    ("text", "changes"),
    [
        ("35rb", {"amount_minor": 35000}),
        ("2 35rb", {"amount_minor": 35000}),
        ("1 McDonalds", {"transaction_name": "McDonalds"}),
        ("3 transport", {"category": "Transport"}),
        ("3 4", {"category": "Business Expense"}),
        ("3 makanan", {"category": "Makan"}),
        ("3  business   expense", {"category": "Business Expense"}),
    ],
)
def test_a_numbered_field_or_a_bare_amount_changes_only_that(
    text: str, changes: DraftChanges
) -> None:
    assert _read(text) == EditReading(changes)


@pytest.mark.parametrize(
    ("text", "changes"),
    [
        ("1. kopi susu", {"transaction_name": "kopi susu"}),
        ("1: kopi", {"transaction_name": "kopi"}),
        ("2) 35rb", {"amount_minor": 35000}),
        ("3. makan", {"category": "Makan"}),
    ],
)
def test_a_field_number_with_a_dot_bracket_or_colon_is_still_the_field(
    text: str, changes: DraftChanges
) -> None:
    assert _read(text) == EditReading(changes)


@pytest.mark.parametrize(
    ("text", "changes"),
    [
        ("jadi 25rb", {"amount_minor": 25000}),
        ("Ubah kopi susu 25rb", {"transaction_name": "kopi susu", "amount_minor": 25000}),
        ("ganti jadi 30rb", {"amount_minor": 30000}),
        ("ubah 1 roti", {"transaction_name": "roti"}),
        ("change it to 30rb", {"amount_minor": 30000}),
        ("make it 30rb", {"amount_minor": 30000}),
    ],
)
def test_a_filler_before_the_edit_is_dropped_not_made_the_name(
    text: str, changes: DraftChanges
) -> None:
    assert _read(text) == EditReading(changes)


def test_a_japanese_filler_after_the_edit_is_dropped() -> None:
    change_to = "\u306b\u5909\u66f4"  # "に変更", "change to", which ends the sentence
    reading = read_edit(f"30000\u5186{change_to}", Currency.JPY, CATEGORIES)
    assert reading == EditReading({"amount_minor": 30000})


def test_ganti_alone_is_kept_as_part_of_a_name() -> None:
    assert _read("ganti oli 150rb") == EditReading(
        {"transaction_name": "ganti oli", "amount_minor": 150000}
    )


def test_a_filler_is_dropped_only_as_a_whole_word() -> None:
    assert _read("Jadilah Kafe 25rb") == EditReading(
        {"transaction_name": "Jadilah Kafe", "amount_minor": 25000}
    )


def test_a_filler_alone_is_not_dropped_into_an_empty_edit() -> None:
    assert _read("jadi") == "not_read"


@pytest.mark.parametrize(
    ("value", "category"),
    [
        ("\u00b2", "Transport"),
        ("\u2460", "Makan"),
        ("\uff12", "Transport"),
        ("\u0662", "Transport"),
    ],
)
def test_three_and_a_number_like_character_picks_its_whole_value_on_the_list(
    value: str, category: str
) -> None:
    # "²" is a digit to isdigit, which int() refuses: this also guards the isdecimal check.
    assert _read(f"3 {value}") == EditReading({"category": category})


@pytest.mark.parametrize("value", ["\u00bd", "\u0f2b", "1000", "12 34", "\u216b", "9" * 4400])
def test_three_and_a_number_that_is_no_list_item_is_off_the_list_not_a_new_name(
    value: str,
) -> None:
    # "½", Tibetan one and a half, too long, two numbers, Roman twelve.
    assert _read(f"3 {value}") == "off_list"


def test_a_correction_splits_name_before_the_amount_and_category_after() -> None:
    assert _read("Kopi Latte 25rb makanan") == EditReading(
        {"transaction_name": "Kopi Latte", "amount_minor": 25000, "category": "Makan"}
    )


def test_a_letter_that_lengthens_in_lower_case_keeps_the_split_and_its_capital() -> None:
    dotted_capital_i = "\u0130"  # "İ": lower() makes it "i" and a combining dot
    reading = _read(f"{dotted_capital_i}kan 25rb makan")
    assert reading == EditReading(
        {"transaction_name": f"{dotted_capital_i}kan", "amount_minor": 25000, "category": "Makan"}
    )


def test_a_name_after_a_lengthening_letter_keeps_the_split_too() -> None:
    reading = _read("Kopi \u0130stanbul 30rb")
    assert reading == EditReading({"transaction_name": "Kopi \u0130stanbul", "amount_minor": 30000})


def test_an_amount_first_takes_a_listed_category_of_several_words_at_the_end() -> None:
    assert _read("60rb kopi business expense") == EditReading(
        {"amount_minor": 60000, "transaction_name": "kopi", "category": "Business Expense"}
    )


def test_an_amount_first_with_one_word_that_files_somewhere_renames_instead() -> None:
    assert _read("60rb kopi") == EditReading({"amount_minor": 60000, "transaction_name": "kopi"})


def test_an_amount_first_with_a_category_alone_changes_amount_and_category() -> None:
    assert _read("60rb makan") == EditReading({"amount_minor": 60000, "category": "Makan"})


def test_a_category_not_on_the_list_is_offered_as_a_new_one() -> None:
    assert _read("3 bisnis") == EditReading({}, new_category="bisnis")
    assert _read("kopi 25rb bisnis") == EditReading(
        {"transaction_name": "kopi", "amount_minor": 25000}, new_category="bisnis"
    )


def test_an_unclear_amount_comes_back_as_the_choices() -> None:
    assert _read("25") == EditReading({}, amount_choices=(25, 25000))
    assert _read("roti 25 makan") == EditReading(
        {"transaction_name": "roti", "category": "Makan"}, amount_choices=(25, 25000)
    )


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("1", "empty_name"),
        ("1 " + "x" * (MAX_ENTRY_NAME_CHARS + 1), "long_name"),
        ("kartu 4111 1111 1111 1111 25rb", "not_read"),
        ("2", "amount_not_read"),
        ("0", "amount_not_read"),
        ("-5rb", "amount_not_read"),
        ("kopi 0 makan", "amount_not_read"),
        ("3", "no_category"),
        ("3 0", "off_list"),
        ("3 6", "off_list"),
        ("mcdonalds", "not_read"),
        ("kopi 25rb roti 10rb", "not_read"),
    ],
)
def test_what_changes_nothing_says_why(text: str, problem: EditProblem) -> None:
    assert _read(text) == problem


def test_a_yen_draft_reads_a_plain_number_as_yen() -> None:
    assert read_edit("500", Currency.JPY, CATEGORIES) == EditReading({"amount_minor": 500})


def test_only_a_numbered_edit_or_a_bare_amount_is_a_quick_fix() -> None:
    assert is_quick_fix("1 roti", Currency.IDR) and is_quick_fix("40rb", Currency.IDR)
    assert not is_quick_fix("bensin 50rb", Currency.IDR)


def test_an_unclear_bare_amount_with_readings_is_a_quick_fix() -> None:
    assert is_quick_fix("25", Currency.IDR)  # Rp25 or Rp25.000: still an edit


def test_a_message_whose_amount_is_refused_outright_is_no_quick_fix() -> None:
    half = "\u00bd"
    assert not is_quick_fix(f"ayam {half} kg 30rb", Currency.IDR)  # foreign digits


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _editing_state() -> tuple[ChatState, Clock]:
    clock = Clock()
    state = ChatState(clock=clock)
    state.keep_draft("person", OpenDraft("draft-1", "card"))
    state.ask_edit("person", DraftEditing("draft-1", clock(), CATEGORIES))
    return state, clock


def test_an_edit_runs_out_after_its_time() -> None:
    state, clock = _editing_state()
    clock.now += EDIT_QUESTION_SECONDS - 1
    assert state.editing_of("person") is not None
    clock.now += 1
    assert state.editing_of("person") is None


def test_an_edit_ends_when_its_draft_is_replaced_or_taken() -> None:
    state, _ = _editing_state()
    state.keep_draft("person", OpenDraft("draft-2", "card"))
    assert state.editing_of("person") is None
    state, _ = _editing_state()
    state.take_draft("person")
    assert state.editing_of("person") is None
