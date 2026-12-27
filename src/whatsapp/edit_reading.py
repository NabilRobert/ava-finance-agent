"""Reads the message after "ubah" (D109) as changes to a draft, in the card's order. Pure.

- "1 mcdonalds" is a new name, "2 35rb" or a bare "35rb" a new amount, and "3 makan" or
  "3 2" a category by its name or its number on the list Yosan showed.
- Anything else is a full correction, split by its one amount: the words before it are the
  name and the words after it the category ("kopi latte 25rb makan"). With the amount first
  ("60rb kopi makan"), a known category at the end is the category and the rest the name.
- A filler around the edit ("jadi 25rb", "ubah kopi 25rb", "500円に変更") is dropped first
  (words.py), so it never becomes the name.
- A category is known by its name or, for a built-in, by one of the words that file an
  entry there ("makanan" is Makan). A name that isn't known is offered as a new category.

The amount is read as Telegram's ✏️ reads it (home_currency.parse_amount_in), so an unclear
one ("25") comes back as the choices to pick from.
"""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal

from ava.parsing.amount import Ambiguous, Currency, clean_text, find_amounts
from ava.parsing.home_currency import parse_amount_in
from ava.parsing.keywords import SALARY_CATEGORY, SALARY_WORDS
from ava.parsing.name_matching import fold_name
from ava.parsing.starter_words import STARTER_WORDS
from ava.request.fields import MAX_ENTRY_NAME_CHARS
from ava_client import DraftChanges
from whatsapp.choice_numbers import read_choice_number
from whatsapp.words import without_edit_filler

# "1", "2" or "3", then what that field becomes; nothing after the number is an empty edit.
# The number may carry a dot, bracket or colon, as people number a list: "1. kopi", "2) 35rb".
FIELD_PATTERN: Final = re.compile(r"([123])[.):]?(?: (.*))?")
NAME_FIELD: Final = "1"
AMOUNT_FIELD: Final = "2"
CATEGORY_FIELD: Final = "3"
# The words that file an entry under a built-in category, so "3 makanan" is Makan.
CATEGORY_WORDS: Final[Mapping[str, frozenset[str]]] = {
    **STARTER_WORDS,
    SALARY_CATEGORY: SALARY_WORDS,
}

EditProblem = Literal[
    "empty_name",  # "1" with no name after it
    "long_name",  # longer than an entry's name may be
    "amount_not_read",  # not one amount, zero, negative or over the limit
    "no_category",  # "3" with nothing after it
    "off_list",  # "3 9" on a list of seven
    "not_read",  # no field number and no single amount to split by
]
"""Why a message after "ubah" changes nothing; Yosan says so and keeps waiting."""


@dataclass(frozen=True)
class EditReading:
    """What a message after "ubah" changes on the draft."""

    changes: DraftChanges
    amount_choices: tuple[int, ...] = ()  # an unclear amount's readings, to pick from
    new_category: str | None = None  # a category name not on the list; None: none asked


type Reading = EditReading | EditProblem


def read_edit(text: str, currency: Currency, categories: tuple[str, ...]) -> Reading:
    """The changes `text` asks for, with `categories` the numbered list Yosan showed."""
    spaced = _spaced(text)
    field = FIELD_PATTERN.fullmatch(spaced)
    if field is not None:
        return _field(field[1], field[2] or "", currency, categories)
    amount = parse_amount_in(spaced, currency)
    if amount is not None:
        return _amount(amount)
    return _correction(spaced, currency, categories)


def is_quick_fix(text: str, currency: Currency) -> bool:
    """A numbered edit or a bare amount: still an edit right after one (D109). Elsewhere a bare
    amount waits for its name (D112); right after an edit it changes the open card instead."""
    spaced = _spaced(text)
    if FIELD_PATTERN.fullmatch(spaced) is not None:
        return True
    return _is_amount_read(parse_amount_in(spaced, currency))


def _is_amount_read(amount: int | Ambiguous | None) -> bool:
    """An amount, or readings to pick from. A refusal with nothing to offer (foreign digits,
    zero, signed, too big) is not: "ayam ½ kg 30rb" is a new entry, not an amount edit."""
    if isinstance(amount, int):
        return True
    return amount is not None and bool(amount.candidates)


def _spaced(text: str) -> str:
    """Single-spaced, without a filler such as "jadi" or "change it to" around the edit."""
    return without_edit_filler(" ".join(text.split()))


def _field(number: str, value: str, currency: Currency, categories: tuple[str, ...]) -> Reading:
    if number == NAME_FIELD:
        return _name(value)
    if number == AMOUNT_FIELD:
        return _amount(parse_amount_in(value, currency)) if value else "amount_not_read"
    if not value:
        return "no_category"
    return _category(value, categories)


def _name(value: str) -> Reading:
    if not value:
        return "empty_name"
    if len(value) > MAX_ENTRY_NAME_CHARS:
        return "long_name"
    return EditReading({"transaction_name": value})


def _amount(amount: int | Ambiguous | None) -> Reading:
    if isinstance(amount, int):
        return EditReading({"amount_minor": amount})
    if amount is None or not amount.candidates:
        return "amount_not_read"  # Ambiguous with nothing to offer: zero, signed, too big
    return EditReading({}, amount_choices=amount.candidates)


def _listed(number: int, categories: tuple[str, ...]) -> Reading:
    if not 1 <= number <= len(categories):
        return "off_list"
    return EditReading({"category": categories[number - 1]})


def _category(value: str, categories: tuple[str, ...]) -> Reading:
    """A category by its number on the list, its name, or a new name to offer. Something
    made only of digits or number-like characters is never offered as a name: it picks
    the list's item, or is off the list."""
    if _is_number_like(value):
        position = _list_position(value)
        return "off_list" if position is None else _listed(position, categories)
    known = known_category(value, categories)
    if known is None:
        return EditReading({}, new_category=value)
    return EditReading({"category": known})


def _is_number_like(value: str) -> bool:
    """Only digits and number-like characters ("12", "²", "½", "①"), spaces aside: Unicode's
    number categories (Nd, Nl, No)."""
    characters = "".join(value.split())
    return all(unicodedata.category(character).startswith("N") for character in characters)


def _list_position(value: str) -> int | None:
    """The list item a number-like `value` names: a short decimal number of any script, or
    one character whose value is whole ("²" and "①" are 2 and 1). None for anything else,
    such as "½" or a number too long for any list."""
    position = read_choice_number(value)
    if position is not None or len(value) != 1:
        return position
    worth = unicodedata.numeric(value, None)  # None: no numeric value at all
    if worth is None or not worth.is_integer():
        return None
    return int(worth)


def known_category(value: str, categories: tuple[str, ...]) -> str | None:
    """The listed category `value` names, or a built-in one of its words files under."""
    wanted = value.casefold()
    for category in categories:
        if category.casefold() == wanted:
            return category
    wanted = fold_name(value)
    for category, words in CATEGORY_WORDS.items():
        if category in categories and wanted in words:
            return category
    return None


def _correction(spaced: str, currency: Currency, categories: tuple[str, ...]) -> Reading:
    """A full correction, split by its one amount."""
    cleaned = clean_text(spaced)
    amounts = find_amounts(cleaned)
    if len(amounts) != 1:
        return "not_read"
    found = amounts[0]
    amount = _amount(parse_amount_in(cleaned[found.start : found.end], currency))
    if not isinstance(amount, EditReading):
        return amount
    source, start, end = _in_typed_text(spaced, cleaned, found.start, found.end)
    before, after = source[:start].strip(), source[end:].strip()
    if before:
        return _joined(amount, _name(before), _category(after, categories) if after else None)
    return _joined(amount, *_trailing_category(after, categories))


def _in_typed_text(spaced: str, cleaned: str, start: int, end: int) -> tuple[str, int, int]:
    """The text to cut the name and category from, and the amount's span in it. That is the
    text as typed when clean_text only lower-cased it, so the name keeps its capitals; since
    lower-casing can lengthen a letter ("İ" becomes "i" and a combining dot), the span is
    mapped back letter by letter. Anything else clean_text changed: the cleaned text."""
    if cleaned != spaced.lower():
        return cleaned, start, end
    typed_at: list[int] = []  # for each lower-cased position, the typed letter it came from
    for index, letter in enumerate(spaced):
        typed_at.extend([index] * len(letter.lower()))
    typed_at.append(len(spaced))
    return spaced, typed_at[start], typed_at[end]


def _trailing_category(
    rest: str, categories: tuple[str, ...]
) -> tuple[Reading | None, Reading | None]:
    """(name, category) from what follows a leading amount. A listed name at the end is the
    category; a built-in's word counts only with a name before it, so "60rb kopi" renames."""
    words = rest.split()
    for size in range(len(words), 0, -1):
        name_words, ending = words[:-size], " ".join(words[-size:])
        known = known_category(ending, categories)
        is_listed_name = known is not None and known.casefold() == ending.casefold()
        if known is not None and (is_listed_name or name_words):
            name = _name(" ".join(name_words)) if name_words else None
            return name, EditReading({"category": known})
    return (_name(rest) if rest else None), None


def _joined(*readings: Reading | None) -> Reading:
    """One reading from the parts of a correction; the first problem wins."""
    changes: DraftChanges = {}
    choices: tuple[int, ...] = ()
    new_category: str | None = None
    for reading in readings:
        if reading is None:
            continue
        if not isinstance(reading, EditReading):
            return reading
        changes.update(reading.changes)
        choices = choices or reading.amount_choices
        new_category = new_category or reading.new_category
    return EditReading(changes, choices, new_category)
