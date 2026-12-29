"""Dishes and drinks over the groceries in them: "jus semangka" is Makan, "semangka" Belanja.

The longest listed phrase decides a name's category (starter_words.py), so an ingredient
("semangka", "kangkung") beats a short dish word ("jus", "tumis"). These words, kept as data
in category_words/dish_words.txt, turn a Belanja name into Makan when they sit in it
outside the phrase that won. Inside it they change nothing: "minyak goreng" and "tepung
goreng" are listed Belanja phrases. Only Belanja moves; any other category stays as found.
"""

from importlib import resources
from typing import Final

from ava.parsing.name_matching import fold_name

DISH_WORDS_FILE: Final = "dish_words.txt"
GROCERIES: Final = "Belanja"
MEALS: Final = "Makan"


def _load_dish_words() -> tuple[tuple[str, ...], ...]:
    """Each listed dish word as its folded words: ("asam", "manis")."""
    text = (
        resources.files("ava.parsing.category_words").joinpath(DISH_WORDS_FILE).read_text("utf-8")
    )
    words: list[tuple[str, ...]] = []
    for line in text.splitlines():
        entry = line.strip()
        if entry and not entry.startswith("#"):
            words.append(tuple(fold_name(entry).split()))
    return tuple(words)


DISH_WORDS: Final = _load_dish_words()


def _has_run(words: list[str], run: tuple[str, ...]) -> bool:
    width = len(run)
    return any(tuple(words[start : start + width]) == run for start in range(len(words)))


def with_dishes_first(name: str, phrase: str, category: str) -> str:
    """The category, as Makan when a Belanja name also names a dish or drink."""
    if category != GROCERIES:
        return category
    name_words = fold_name(name).split()
    phrase_words = phrase.split()
    for run in DISH_WORDS:
        if _has_run(name_words, run) and not _has_run(phrase_words, run):
            return MEALS
    return category
