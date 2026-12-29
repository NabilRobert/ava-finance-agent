"""What kind of thing a name is, where the longest listed phrase gets it wrong.

The longest listed phrase decides a name's category (starter_words.py). Three kinds of word,
each a data file in category_words/, then correct it. Only Makan and Belanja names move;
any other category stays as found ("cuci motor" is Transport, "kotak amal" Lainnya).

- A dish or drink over the groceries in it (dish_words.txt): "jus semangka" and "alpukat
  latte" are Makan, though "semangka" and "alpukat" are Belanja. The word counts only
  outside the phrase that won, so the listed "minyak goreng" stays Belanja.
- Said first, a thing for food (kitchen_words.txt) is Belanja: "tusuk sate", "gelas jus".
  Indonesian says the thing first, so "nasi kotak" stays Makan.
- Said first, a service on clothes or shoes (service_words.txt) is Lainnya, where laundry
  goes: "jahit celana", "sol sepatu". "mesin jahit" starts with the machine and stays
  Belanja.
"""

from importlib import resources
from typing import Final

from ava.parsing.name_matching import fold_name

DISH_WORDS_FILE: Final = "dish_words.txt"
KITCHEN_WORDS_FILE: Final = "kitchen_words.txt"
SERVICE_WORDS_FILE: Final = "service_words.txt"
GROCERIES: Final = "Belanja"
MEALS: Final = "Makan"
SERVICES: Final = "Lainnya"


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
SERVICE_WORDS: Final = frozenset(words[0] for words in _load_words(SERVICE_WORDS_FILE))


def _has_run(words: list[str], run: tuple[str, ...]) -> bool:
    width = len(run)
    return any(tuple(words[start : start + width]) == run for start in range(len(words)))


def _names_a_dish(name_words: list[str], phrase: str) -> bool:
    phrase_words = phrase.split()
    return any(_has_run(name_words, run) and not _has_run(phrase_words, run) for run in DISH_WORDS)


def category_by_kind(name: str, phrase: str, category: str) -> str:
    """The category the phrase gave, corrected for a thing for food, a service or a dish."""
    if category not in (MEALS, GROCERIES):
        return category
    name_words = fold_name(name).split()
    first_word = name_words[0] if name_words else ""
    if first_word in KITCHEN_WORDS:
        return GROCERIES
    if category != GROCERIES:
        return category
    if first_word in SERVICE_WORDS:
        return SERVICES
    if _names_a_dish(name_words, phrase):
        return MEALS
    return category
