"""The starter word lists: which spending category a name's words put it in (D31, D123).

The words are data, one phrase per line, in src/ava/parsing/category_words/<folder>/
<category>.txt (that folder's __init__.py says how to add one). Each folder is a language
(id, en, ja) or the brands, which read the same in every language. A phrase belongs to one
category only: loading fails if two files disagree.

`starter_category` is the second step of choosing a category (entries/categories.py),
after the words the owner taught Yosan and the names of their own categories. Lainnya has
words of its own ("zakat", "haircut"), so a name the lists place there needs no model.

A line starting with "@" lists a place ("@bioskop", "@rumah sakit"): it names its category
only when nothing else in the name does. "Popcorn bioskop" is food and "parkir rumah sakit"
is parking, though the place is the longer phrase.

English names the thing last, so when every phrase found is English the last one wins:
"airport sandwich" is food. Otherwise the longest wins, then the first ("sabun mobil").
A dish or drink word then beats the groceries in it ("jus semangka", dish_words.py).
"""

from dataclasses import dataclass
from importlib import resources
from importlib.resources.abc import Traversable
from typing import Final

from ava.parsing.dish_words import with_dishes_first
from ava.parsing.keywords import SPENDING_CATEGORIES
from ava.parsing.name_matching import fold_name, phrase_in_name

WORD_FOLDERS: Final = ("id", "en", "ja", "brands")
ENGLISH_FOLDER: Final = "en"
COMMENT_MARK: Final = "#"
PLACE_MARK: Final = "@"


@dataclass(frozen=True)
class Listed:
    """One phrase of a word file; `is_place` when the line starts with PLACE_MARK."""

    phrase: str
    is_place: bool


def _phrases_in(file: Traversable) -> list[Listed]:
    phrases: list[Listed] = []
    for line in file.read_text("utf-8").splitlines():
        text = line.strip()
        if not text or text.startswith(COMMENT_MARK):
            continue
        is_place = text.startswith(PLACE_MARK)
        phrases.append(Listed(fold_name(text.removeprefix(PLACE_MARK)), is_place))
    return phrases


def _category_files(folders: tuple[str, ...] = WORD_FOLDERS) -> list[tuple[str, Traversable]]:
    """Each word file of these folders with the category it lists, in a fixed order."""
    root = resources.files("ava.parsing.category_words")
    files: list[tuple[str, Traversable]] = []
    for folder in folders:
        for category in SPENDING_CATEGORIES:
            file = root.joinpath(folder, f"{category.lower()}.txt")
            if file.is_file():
                files.append((category, file))
    return files


def load_starter_phrases() -> dict[str, str]:
    """Every listed phrase, folded, with its category."""
    category_of: dict[str, str] = {}
    for category, file in _category_files():
        for listed in _phrases_in(file):
            already = category_of.setdefault(listed.phrase, category)
            if already != category:
                message = (
                    f"{listed.phrase!r} is listed under both {already} and {category}: keep one"
                )
                raise ValueError(message)
    return category_of


def load_english_phrases() -> frozenset[str]:
    """The phrases of the English word files, folded: English names the thing last. Brands
    stay out, since a brand often comes first and is the thing ("chatime brown sugar")."""
    english: set[str] = set()
    for _category, file in _category_files(folders=(ENGLISH_FOLDER,)):
        english.update(listed.phrase for listed in _phrases_in(file))
    return frozenset(english)


def load_starter_places() -> frozenset[str]:
    """The listed phrases marked as places, folded."""
    places: set[str] = set()
    for _category, file in _category_files():
        places.update(listed.phrase for listed in _phrases_in(file) if listed.is_place)
    return frozenset(places)


STARTER_PHRASES: Final = load_starter_phrases()
ALL_STARTER_PHRASES: Final = frozenset(STARTER_PHRASES)
STARTER_PLACES: Final = load_starter_places()
_THING_PHRASES: Final = ALL_STARTER_PHRASES - STARTER_PLACES
_ENGLISH_PHRASES: Final = load_english_phrases()
STARTER_WORDS: Final[dict[str, frozenset[str]]] = {
    category: frozenset(phrase for phrase, listed in STARTER_PHRASES.items() if listed == category)
    for category in SPENDING_CATEGORIES
}


def starter_category(name: str) -> str | None:
    """The category the lists put this name in: what was bought first, then where; None when
    no listed phrase is in it."""
    things = phrase_in_name(
        name, _THING_PHRASES, outside=STARTER_PLACES, last_wins=_ENGLISH_PHRASES
    )
    phrase = things or phrase_in_name(name, STARTER_PLACES)
    if phrase is None:
        return None
    return with_dishes_first(name, phrase, STARTER_PHRASES[phrase])
