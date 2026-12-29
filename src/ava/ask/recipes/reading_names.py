"""The names in an entries question (D155): words no table knows, side by side, form one
name ("toko kenanga"); "and", "sm" or a comma between two names asks for either ("grab sm
gojek"). Anything else between two names ("kopi di indomaret": coffee AT indomaret, not
either) has no reading, and neither has a joiner that joins no two names ("bulan ini dan
bulan lalu"). Whether a name is really one is for the owner's entries to say (answer.py).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from ava.ask.plain_tokens import Role, Token

# What may sit between two names that ask for either: a joiner or a mark, and fillers.
BETWEEN_NAMES: Final[frozenset[Role]] = frozenset({"joiner", "break", "filler"})
JOINING: Final[frozenset[Role]] = frozenset({"joiner", "break"})
MAX_NAME_WORDS: Final = 4  # "toko rahasia kenanga": a longer run is a sentence, not a name


@dataclass(frozen=True)
class Names:
    names: tuple[str, ...]
    # A category written right beside the only name ("makan siang": Makan, then "siang"),
    # with the name both make together ("makan siang"); None when there is none.
    joined_with_category: str | None = None


def _runs(pieces: Sequence[Token]) -> tuple[list[list[str]], list[set[Role]]] | None:
    """The runs of unknown words, and the roles between each two; None if a joiner sits
    anywhere but between two runs."""
    runs: list[list[str]] = []
    between: list[set[Role]] = []
    since_last: set[Role] = set()
    for index, piece in enumerate(pieces):
        if piece.role != "unknown":
            since_last.add(piece.role)
            continue
        if index > 0 and pieces[index - 1].role == "unknown":
            runs[-1].append(str(piece.value))
            continue
        if runs:
            between.append(since_last)
        elif "joiner" in since_last:
            return None  # "dan kopi": a joiner before the first name
        runs.append([str(piece.value)])
        since_last = set()
    if "joiner" in since_last:
        return None  # "kopi dan": a joiner after the last name, or with no name at all
    return runs, between


def _joined_with_category(pieces: Sequence[Token], name: str) -> str | None:
    """ "makan siang" when the Makan category's word sits right before or after the name."""
    for index, piece in enumerate(pieces):
        if piece.role != "category":
            continue
        word = str(piece.value).casefold()
        if index + 1 < len(pieces) and pieces[index + 1].role == "unknown":
            return f"{word} {name}"
        if index > 0 and pieces[index - 1].role == "unknown":
            return f"{name} {word}"
    return None


def names_of(pieces: Sequence[Token]) -> Names | None:
    """The question's names; None when two of them sit apart or a joiner joins nothing."""
    found = _runs(pieces)
    if found is None:
        return None
    runs, between = found
    for roles in between:
        if not roles <= BETWEEN_NAMES or not roles & JOINING:
            return None
    if any(len(run) > MAX_NAME_WORDS for run in runs):
        return None
    names = tuple(" ".join(run) for run in runs)
    joined = _joined_with_category(pieces, names[0]) if len(names) == 1 else None
    return Names(names, joined)
