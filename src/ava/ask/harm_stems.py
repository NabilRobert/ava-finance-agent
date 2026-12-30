"""Whether a message holds a harm stem ("mati", "bunuh", "die"), for the holding route (bug 225).

"utang 30jt, cuma mati jalan keluarnya" holds a loan and an amount, but is no card to fill in:
the AI reads it, and its prompt has the kind line. A stem never gives the kind line itself
(ask/kind_line.py does, from its own words); it only chooses who reads the message, and a false
flag costs one AI answer. not_harm.txt goes first, as for the kind line: "hp mati" is a phone.
"""

from importlib.resources import files
from typing import Final, Literal

from ava.ask.kind_line import NOT_HARM, THING
from ava.ask.plain_tokens import normalized
from ava.ask.role_words import RoleFile, load_phrases, read_roles

type StemRole = Literal["stem"]

WORDS: Final = files("ava.ask.harm_stem_words")
STEMS: Final = load_phrases(
    WORDS, [RoleFile[StemRole]((language, "stems.txt"), "stem") for language in ("id", "en")]
)


def has_harm_stem(text: str) -> bool:
    plain = normalized(text)
    for phrase in NOT_HARM:
        plain = phrase.pattern.sub(THING, plain)
    return bool(read_roles(plain, STEMS)[0])
