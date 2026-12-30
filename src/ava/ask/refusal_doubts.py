"""When a code refusal is unsure, so the message goes to Ask instead (bug 229).

The advice and off-topic refusals (ask/router.py) are right for "mending saham atau emas" and
"resep nasi goreng gimana", but came for a stressed person, for tips and for a comparison of
two spendings too. Beside a stress word (the kind line's despair and tired files), a saving word
(the tips' own), a comparing word or a word for the person's own spending, code doesn't refuse:
the model answers, and its prompt refuses what isn't finance. A false flag costs one AI answer.
"""

from importlib.resources import files
from typing import Final, Literal

from ava.ask.plain_tokens import normalized
from ava.ask.role_words import RoleFile, RolePhrase, load_phrases, read_roles

type DoubtRole = Literal["stress", "saving", "comparing", "own_spending"]

LANGUAGES: Final = ("id", "en")  # Indonesian first; Japanese is off (D154)
# Each words folder with its files and the role they have here.
FOLDERS: Final[tuple[tuple[str, tuple[tuple[str, DoubtRole], ...]], ...]] = (
    (
        "ava.ask.refusal_doubt_words",
        (("comparing.txt", "comparing"), ("own_spending.txt", "own_spending")),
    ),
    ("ava.ask.kind_line_words", (("despair.txt", "stress"), ("tired.txt", "stress"))),
    ("ava.ask.saving_tips_words", (("saves.txt", "saving"), ("cuts.txt", "saving"))),
)


def _folder_phrases(
    package: str, names: tuple[tuple[str, DoubtRole], ...]
) -> list[RolePhrase[DoubtRole]]:
    role_files = [
        RoleFile[DoubtRole]((language, name), role)
        for language in LANGUAGES
        for name, role in names
    ]
    return load_phrases(files(package), role_files)


# Read folder by folder: a word may stand in another folder's file too ("hemat" is a tip's word
# and a comparing one's part), which one load would refuse as a word in two roles.
PHRASES: Final = [_folder_phrases(package, names) for package, names in FOLDERS]


def makes_a_refusal_unsure(text: str) -> bool:
    """Whether `text` holds a stress, saving, comparing or own-spending word."""
    plain = normalized(text)
    return any(read_roles(plain, phrases)[0] for phrases in PHRASES)
