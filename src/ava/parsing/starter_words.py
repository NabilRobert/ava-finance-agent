"""The starter word lists: which spending category a name's words put it in (D31, D123).

The words are data, one phrase per line, in src/ava/parsing/category_words/<folder>/
<category>.txt (that folder's __init__.py says how to add one). Each folder is a language
(id, en, ja) or the brands, which read the same in every language. A phrase belongs to one
category only: loading fails if two files disagree.

`starter_category` is the second step of choosing a category (entries/categories.py),
after the words the owner taught Yosan and the names of their own categories. Lainnya has
words of its own ("zakat", "haircut"), so a name the lists place there needs no model.
"""

from importlib import resources
from importlib.resources.abc import Traversable
from typing import Final

from ava.parsing.keywords import SPENDING_CATEGORIES
from ava.parsing.name_matching import fold_name, phrase_in_name

WORD_FOLDERS: Final = ("id", "en", "ja", "brands")
COMMENT_MARK: Final = "#"


def _phrases_in(file: Traversable) -> list[str]:
    phrases: list[str] = []
    for line in file.read_text("utf-8").splitlines():
        phrase = fold_name(line)
        if phrase and not phrase.startswith(COMMENT_MARK):
            phrases.append(phrase)
    return phrases


def _category_files() -> list[tuple[str, Traversable]]:
    """Each word file with the category it lists, in a fixed order."""
    root = resources.files("ava.parsing.category_words")
    files: list[tuple[str, Traversable]] = []
    for folder in WORD_FOLDERS:
        for category in SPENDING_CATEGORIES:
            file = root.joinpath(folder, f"{category.lower()}.txt")
            if file.is_file():
                files.append((category, file))
    return files


def load_starter_phrases() -> dict[str, str]:
    """Every listed phrase, folded, with its category."""
    category_of: dict[str, str] = {}
    for category, file in _category_files():
        for phrase in _phrases_in(file):
            listed = category_of.setdefault(phrase, category)
            if listed != category:
                message = f"{phrase!r} is listed under both {listed} and {category}: keep one"
                raise ValueError(message)
    return category_of


STARTER_PHRASES: Final = load_starter_phrases()
ALL_STARTER_PHRASES: Final = frozenset(STARTER_PHRASES)
STARTER_WORDS: Final[dict[str, frozenset[str]]] = {
    category: frozenset(phrase for phrase, listed in STARTER_PHRASES.items() if listed == category)
    for category in SPENDING_CATEGORIES
}


def starter_category(name: str) -> str | None:
    """The category the lists put this name in; None when no listed phrase is in it."""
    phrase = phrase_in_name(name, ALL_STARTER_PHRASES)
    return None if phrase is None else STARTER_PHRASES[phrase]
