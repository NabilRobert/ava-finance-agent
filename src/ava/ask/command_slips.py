"""A command typed with one wrong letter (D158): "lapot" for "lapor", "bantuna" for
"bantuan". The chat asks which was meant; the command is never run on the guess.

A slip is what D155's second look calls one (recipes/spelling.py). The message must be that
one word: "lapot 20rb" is an entry. A real word is no slip: "lapar" is hungry, "jaket" a
jacket. Short words aren't guessed at, since most four-letter words have a neighbour.

Each chat passes the commands it has, and only ones that show something: never a word that
saves, deletes, agrees, pays or switches.
"""

import re
from collections.abc import Iterable
from importlib.resources import files
from typing import Final

from ava.ask.plain_tokens import STATIC_LEXICON
from ava.ask.recipes.spelling import words_one_slip_from
from ava.ask.role_words import phrase_lines
from ava.ask.router import has_fixed_reply
from ava.parsing.starter_words import starter_category
from ava.parsing.typed_words import is_never_a_name, normal_word

SHORTEST_GUESSED: Final = 5
COMMAND_START: Final = "/"
ONE_WORD: Final = re.compile(r"[a-z]+")
MEANING_MARK: Final = ":"  # real_words.txt: "lapar: hungry"
REAL_WORDS: Final = frozenset(
    line.partition(MEANING_MARK)[0]
    for line in phrase_lines(files("ava.ask.command_words"), ("real_words.txt",))
)


def meant_command(text: str, commands: Iterable[str]) -> str | None:
    """The one command `text` is a slip of; None for anything else, a word near two
    commands included."""
    written = normal_word(text).removeprefix(COMMAND_START)
    if len(written) < SHORTEST_GUESSED or ONE_WORD.fullmatch(written) is None:
        return None
    guessable = [command for command in commands if len(command) >= SHORTEST_GUESSED]
    near = words_one_slip_from(written, guessable)
    if len(near) != 1 or written in guessable or _is_real_word(written):
        return None
    return next(iter(near))


def _is_real_word(word: str) -> bool:
    """A word some reader or list knows already: a thing bought, a question's word, a
    greeting, a typed word, or one only real_words.txt has."""
    return (
        word in REAL_WORDS
        or word in STATIC_LEXICON
        or is_never_a_name(word)
        or has_fixed_reply(word)
        or starter_category(word) is not None
    )
