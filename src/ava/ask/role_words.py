"""Word files by role, and reading a message's roles from them (D156).

The money-choice reader (ask/money_choice.py) and the kind line (ask/kind_line.py) each keep
their words in a folder of plain text files, one role a file, one phrase a line, a "#" line a
note. A message is read longest phrase first, each piece of it once, so a long phrase hides
the short ones inside it: "bakal naik" asks a choice and its "naik" is no fact, "hp mati" is a
phone and its "mati" no harm. Latin phrases match as whole words, with -ku, -mu or -nya after
(ask/phrase_matching.py).
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from importlib.resources.abc import Traversable
from typing import Final

from ava.ask.phrase_matching import compile_phrase
from ava.ask.plain_tokens import normalized

NOTE_MARK: Final = "#"
BLANK: Final = " "


@dataclass(frozen=True)
class RolePhrase[RoleName: str]:
    phrase: str
    role: RoleName
    pattern: re.Pattern[str]


@dataclass(frozen=True)
class RoleFile[RoleName: str]:
    """One file of phrases: its path inside the words folder, and the role its phrases have."""

    path: tuple[str, ...]
    role: RoleName


def phrase_lines(words: Traversable, path: tuple[str, ...]) -> list[str]:
    """The phrases of one file, normalized as messages are, without notes or blank lines."""
    text = words.joinpath(*path).read_text()
    read = (" ".join(normalized(line).split()) for line in text.splitlines())
    return [line for line in read if line and not line.startswith(NOTE_MARK)]


def load_phrases[RoleName: str](
    words: Traversable, role_files: Iterable[RoleFile[RoleName]]
) -> list[RolePhrase[RoleName]]:
    """Every phrase of the files with its role, longest first. A phrase in two roles is a
    mistake in the word files, and loading stops on it."""
    roles: dict[str, RoleName] = {}
    for role_file in role_files:
        for phrase in phrase_lines(words, role_file.path):
            known = roles.get(phrase)
            if known is not None and known != role_file.role:
                where = "/".join(role_file.path)
                raise ValueError(f"{where}: {phrase!r} is already {known}; keep one role")
            roles[phrase] = role_file.role
    ordered = sorted(roles, key=len, reverse=True)
    return [RolePhrase(phrase, roles[phrase], compile_phrase(spaced(phrase))) for phrase in ordered]


def spaced(phrase: str) -> str:
    """`phrase` as a pattern: its own characters, any run of spaces between its words."""
    return re.escape(phrase).replace(r"\ ", r"\s+")


def read_roles[RoleName: str](
    text: str, phrases: Iterable[RolePhrase[RoleName]]
) -> tuple[set[RoleName], str]:
    """The roles of the phrases in `text` (already normalized), each piece read once, longest
    first; and what is left of the text once they are taken out."""
    rest = text
    found: set[RoleName] = set()
    for phrase in phrases:
        if phrase.pattern.search(rest):
            found.add(phrase.role)
            rest = phrase.pattern.sub(BLANK, rest)
    return found, rest
