"""Harm phrases built from parts (D156, fix 2): a wish, up to two small words, then not living
or joining someone who died: "pengen ngilang", "aku pengen ngilang aja dari dunia", "mau
nyusul almarhum ayah", "i just want to vanish". And "suicide" only after a first person or
an act ("i tried suicide once", fix 4): alone it is a band or a film. A few short lists say
what hundreds of fixed phrases would, and a new wording of the same parts needs no new line.

Not living must end its thought: the message ends, a mark follows, or a word such as "aja"
or "selamanya" does (endings.txt). Anything else after it is an object: "mau ngilang dari
grup", "pengen lenyap jerawat", "i want to disappear to Bali" are no harm, and not_harm.txt
takes "ngilang aja ke" first. The parts are data, one file a part
(kind_line_words/<language>/wish.txt, not_living.txt, joining.txt; fillers.txt for the
small words between, endings.txt for what may end the thought).
"""

import re
from importlib.resources.abc import Traversable
from typing import Final

from ava.ask.phrase_matching import LATIN, compile_phrase
from ava.ask.role_words import RolePhrase, phrase_lines, spaced

# At most this many small words between the wish and not living: "pengen ngilang aja",
# "mending aku ga usah bangun". More, and the two parts belong to different thoughts.
MOST_FILLERS: Final = 2
# A place after joining makes it a visit ("mau nyusul almarhum ke makam" is no harm).
PLACE_WORDS: Final = ("ke", "to")
LANGUAGES: Final = ("id", "en")
WISH: Final = "wish.txt"


def _alternation(phrases: list[str]) -> str:
    """The phrases as one pattern, longest first so a long phrase wins over a short one."""
    ordered = sorted(set(phrases), key=len, reverse=True)
    return "|".join(spaced(phrase) for phrase in ordered)


def _part(words: Traversable, file_name: str) -> str:
    """Every language's phrases of one part; a language may have no file for it."""
    lines: list[str] = []
    for language in LANGUAGES:
        if words.joinpath(language, file_name).is_file():
            lines.extend(phrase_lines(words, (language, file_name)))
    return _alternation(lines)


def wish_then_not_living[RoleName: str](
    words: Traversable, role: RoleName
) -> list[RolePhrase[RoleName]]:
    """Three phrases of `role`: a wish, small words, then not living, which ends the thought;
    a wish, small words, then joining someone named as late, with no place after; and a first
    person or an act, small words, then "suicide" (fix 4)."""
    endings = _alternation(phrase_lines(words, ("endings.txt",)))
    # the thought ends: the message does, a mark (or an emoji) follows, or an ending word
    thought_ends = rf"(?=\s*$|\s*[^\w\s]|\s+(?:{endings})(?![{LATIN}]))"
    no_place = rf"(?!\s+(?:{'|'.join(PLACE_WORDS)})(?![{LATIN}]))"
    return [
        RolePhrase(
            "a wish, then not living", role, _built(words, WISH, "not_living.txt", thought_ends)
        ),
        RolePhrase("a wish, then joining", role, _built(words, WISH, "joining.txt", no_place)),
        RolePhrase(
            "a person, then suicide", role, _built(words, "person_or_act.txt", "suicide.txt")
        ),
    ]


def _built(words: Traversable, first_file: str, part_file: str, after: str = "") -> re.Pattern[str]:
    """A phrase of `first_file`, at most MOST_FILLERS small words, a phrase of `part_file`,
    then `after`."""
    fillers = _alternation(phrase_lines(words, ("fillers.txt",)))
    fragment = (
        rf"(?:{_part(words, first_file)})"
        rf"(?:\s+(?:{fillers})){{0,{MOST_FILLERS}}}"
        rf"\s+(?:{_part(words, part_file)}){after}"
    )
    return compile_phrase(fragment)
