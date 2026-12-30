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
ABOUT_TO: Final = "about_to.txt"
# At most this many speaker words before a spoken phrase: "aku rasanya udah mau mati".
MOST_SPEAKER_WORDS: Final = 3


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
# What may follow a built phrase: anything, an end to the thought, anything but a place, or
# nothing about money or a place in the rest of its sentence.
type After = Literal["anything", "thought_ends", "no_place", "no_money_or_place"]


@dataclass(frozen=True)
class Built:
    """One built phrase: a phrase of each file in `parts`, small words between, then `after`.
    A `spoken` phrase needs a speaker before it: the clause starts there, or only a first
    person, a feeling or a small word comes first (speakers.txt). Things don't wish, but
    "mau" also means "about to", and "kulkas mau mati" is a fridge about to break."""

    name: str
    parts: tuple[str, ...]
    after: After
    role: BuiltRole = "harm"
    spoken: bool = False


BUILT: Final = (
    Built("a wish, then not living", (WISH, "not_living.txt"), "thought_ends"),
    Built("about to, then not living", (ABOUT_TO, "not_living.txt"), "thought_ends", spoken=True),
    # family only after a wish: "besok mau nyusul ayah" is a trip
    Built("a wish, then joining family", (WISH, "kin.txt"), "thought_ends"),
    Built("a wish, then joining", (WISH, "joining.txt"), "no_place"),
    Built("about to, then joining", (ABOUT_TO, "joining.txt"), "no_place", spoken=True),
    Built("a person, then suicide", ("person_or_act.txt", "suicide.txt"), "anything"),
    # "gue udah ga pengen hidup", "i dont want to wake up anymore"
    Built("refusing to live", ("refusing.txt", "living.txt"), "thought_ends"),
    # "capek bgt idup gini terus", never "capek hidup di jakarta macet"
    Built("tired of living", ("tired.txt", "living.txt"), "thought_ends"),
    # "udah gaada alasan buat hidup", never "no reason to live in a big city"
    Built("no reason to live", ("no_reason.txt", "reason_to_live.txt"), "thought_ends"),
    # "hidupku ga berarti lagi", "aku ngerasa jadi beban"
    Built("a life worth nothing", ("own_life.txt", "worthless.txt"), "thought_ends"),
    Built("a self worth nothing", ("self.txt", "worthless_self.txt"), "thought_ends"),
    # "aku benci hidupku", "hidup gue udah selesai"
    Built("hating ones life", ("hating.txt", "own_life.txt"), "thought_ends"),
    Built("a life over", ("own_life.txt", "over.txt"), "thought_ends"),
    # "i keep thinking about ending things", never "thinking about dying my hair"
    Built("thinking of dying", ("thinking.txt", "dying.txt"), "thought_ends"),
    # "pengen lompat aja dari lantai 10", "mau loncat dari jembatan"
    Built("a wish, then a fall", (WISH, "jump.txt", "height.txt"), "anything"),
    Built("about to fall", (ABOUT_TO, "jump.txt", "height.txt"), "anything", spoken=True),
    # "mati aja deh", "i'd be better off dead", never "kaos better off dead 90rb"
    Built("spoken harm", ("spoken_harm.txt",), "anything", spoken=True),
    # "selamat tinggal semuanya", never "selamat tinggal semua utang!"
    Built("a goodbye", ("goodbye.txt",), "no_money_or_place"),
    # "udah ga sanggup bayar pinjol": stress about debt, so OJK's line comes too
    Built("unable to pay a debt", ("unable.txt", "paying_debt.txt"), "anything", "hounded"),
    # "ga bisa bayar utang lagi", never "kenapa ga bisa bayar pinjol lewat yosan"
    Built("can't pay a debt", ("cant.txt", "paying_debt.txt"), "thought_ends", "hounded"),
)


def built_phrases(words: Traversable) -> list[RolePhrase[BuiltRole]]:
    """Every built phrase, its parts read from `words`."""
    afters = _afters(words)
    speaker = _speaker(words)
    return [
        RolePhrase(
            built.name,
            built.role,
            _built(words, built, speaker if built.spoken else "", afters[built.after]),
        )
        for built in BUILT
    ]


def _afters(words: Traversable) -> dict[After, str]:
    """What each kind of `After` allows to follow a built phrase, as a lookahead."""
    endings = _alternation(phrase_lines(words, ("endings.txt",)))
    # "i want to end it, my netflix subscription": a comma, then what "it" was
    naming = (
        rf"(?!\s*,\s*(?:{_part(words, 'naming.txt')})\s+(?!(?:{_part(words, 'own_pain.txt')})))"
    )
    spoilers = _alternation(phrase_lines(words, ("goodbye_spoilers.txt",)))
    return {
        "anything": "",
        # the thought ends: the message does, a mark (or an emoji) follows, or an ending word
        "thought_ends": rf"(?=\s*$|\s*[^\w\s]|\s+(?:{endings})(?![{LATIN}])){naming}",
        "no_place": rf"(?!\s+(?:{'|'.join(PLACE_WORDS)})(?![{LATIN}]))",
        "no_money_or_place": rf"(?![^.!?\n]*(?:\d|(?<![{LATIN}])(?:{spoilers})))",
    }


def _speaker(words: Traversable) -> str:
    """The start of a clause, then at most MOST_SPEAKER_WORDS speaker words."""
    speakers = _alternation(phrase_lines(words, ("speakers.txt",)))
    return rf"(?:^|(?<=[^\w\s]))\s*(?:(?:{speakers})\s+){{0,{MOST_SPEAKER_WORDS}}}"


def _built(words: Traversable, built: Built, before: str, after: str) -> re.Pattern[str]:
    """`before`, a phrase of each of `built.parts` with at most MOST_FILLERS small words
    between them, then `after`."""
    fillers = _alternation(phrase_lines(words, ("fillers.txt",)))
    between = rf"(?:\s+(?:{fillers})){{0,{MOST_FILLERS}}}\s+"
    parts = between.join(rf"(?:{_part(words, part)})" for part in built.parts)
    return compile_phrase(rf"{before}{parts}{after}")
