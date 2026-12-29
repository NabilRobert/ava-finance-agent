"""Dishes and drinks over the groceries in them: "jus semangka" is Makan, "semangka" Belanja.
And the other way: a thing for food is Belanja, "gelas jus" and "bumbu rendang".

The longest listed phrase decides a name's category (starter_words.py), so an ingredient
("semangka", "kangkung") beats a short dish word ("jus", "tumis"). These words, kept as data
in category_words/dish_words.txt, turn a Belanja name into Makan when they sit in it
outside the phrase that won. Inside it they change nothing: "minyak goreng" and "tepung
goreng" are listed Belanja phrases. Only Belanja moves; any other category stays as found.

A name whose first word is a kitchen thing or a seasoning (category_words/kitchen_words.txt)
is Belanja when the lists found Makan, whichever phrase won: Indonesian says the thing
first, so "tusuk sate" is skewers and "sate" alone is food.
"""

from importlib import resources
from typing import Final

from ava.parsing.name_matching import fold_name

DISH_WORDS_FILE: Final = "dish_words.txt"
KITCHEN_WORDS_FILE: Final = "kitchen_words.txt"
GROCERIES: Final = "Belanja"
MEALS: Final = "Makan"


def _load_words(file_name: str) -> tuple[tuple[str, ...], ...]:
    """Each listed word of the file as its folded words: ("asam", "manis")."""
    text = resources.files("ava.parsing.category_words").joinpath(file_name).read_text("utf-8")
    words: list[tuple[str, ...]] = []
    for line in text.splitlines():
        entry = line.strip()
        if entry and not entry.startswith("#"):
            words.append(tuple(fold_name(entry).split()))
    return tuple(words)


DISH_WORDS: Final = _load_words(DISH_WORDS_FILE)
KITCHEN_WORDS: Final = frozenset(words[0] for words in _load_words(KITCHEN_WORDS_FILE))


def _has_run(words: list[str], run: tuple[str, ...]) -> bool:
    width = len(run)
    return any(tuple(words[start : start + width]) == run for start in range(len(words)))


def _names_a_dish(name_words: list[str], phrase: str) -> bool:
    phrase_words = phrase.split()
    return any(_has_run(name_words, run) and not _has_run(phrase_words, run) for run in DISH_WORDS)


def with_dishes_first(name: str, phrase: str, category: str) -> str:
    """The category, as Belanja when a food name starts with a thing for food, and as Makan
    when a Belanja name also names a dish or drink."""
    if category not in (MEALS, GROCERIES):
        return category
    name_words = fold_name(name).split()
    if name_words and name_words[0] in KITCHEN_WORDS:
        return GROCERIES
    if category == GROCERIES and _names_a_dish(name_words, phrase):
        return MEALS
    return category
