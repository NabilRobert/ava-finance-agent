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
from dataclasses import dataclass
from importlib.resources.abc import Traversable
from typing import Final, Literal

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


type BuiltRole = Literal["harm", "hounded"]
# What may follow a built phrase: anything, an end to the thought, or anything but a place.
type After = Literal["anything", "thought_ends", "no_place"]


@dataclass(frozen=True)
class Built:
    """One built phrase: a phrase of `first`, small words, a phrase of `second`, then `after`."""

    name: str
    first: str
    second: str
    after: After
    role: BuiltRole = "harm"


BUILT: Final = (
    Built("a wish, then not living", WISH, "not_living.txt", "thought_ends"),
    Built("a wish, then joining", WISH, "joining.txt", "no_place"),
    Built("a person, then suicide", "person_or_act.txt", "suicide.txt", "anything"),
    # "gue udah ga pengen hidup", "i dont want to wake up anymore"
    Built("refusing to live", "refusing.txt", "living.txt", "thought_ends"),
    # "capek bgt idup gini terus", never "capek hidup di jakarta macet"
    Built("tired of living", "tired.txt", "living.txt", "thought_ends"),
    # "udah gaada alasan buat hidup", never "no reason to live in a big city"
    Built("no reason to live", "no_reason.txt", "reason_to_live.txt", "thought_ends"),
    # "udah ga sanggup bayar pinjol": stress about debt, so OJK's line comes too
    Built("unable to pay a debt", "unable.txt", "paying_debt.txt", "anything", "hounded"),
)


def built_phrases(words: Traversable) -> list[RolePhrase[BuiltRole]]:
    """Every built phrase, its parts read from `words`."""
    endings = _alternation(phrase_lines(words, ("endings.txt",)))
    afters: dict[After, str] = {
        "anything": "",
        # the thought ends: the message does, a mark (or an emoji) follows, or an ending word
        "thought_ends": rf"(?=\s*$|\s*[^\w\s]|\s+(?:{endings})(?![{LATIN}]))",
        "no_place": rf"(?!\s+(?:{'|'.join(PLACE_WORDS)})(?![{LATIN}]))",
    }
    return [
        RolePhrase(built.name, built.role, _built(words, built, afters[built.after]))
        for built in BUILT
    ]


def _built(words: Traversable, built: Built, after: str) -> re.Pattern[str]:
    """A phrase of `built.first`, at most MOST_FILLERS small words, a phrase of
    `built.second`, then `after`."""
    fillers = _alternation(phrase_lines(words, ("fillers.txt",)))
    fragment = (
        rf"(?:{_part(words, built.first)})"
        rf"(?:\s+(?:{fillers})){{0,{MOST_FILLERS}}}"
        rf"\s+(?:{_part(words, built.second)}){after}"
    )
    return compile_phrase(fragment)
