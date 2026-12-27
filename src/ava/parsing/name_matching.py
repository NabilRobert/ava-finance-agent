"""Finding a listed phrase inside an entry's name, the same way for every list (D123).

Used for the starter word lists (starter_words.py) and for the owner's own category names
(entries/categories.py). Both sides are folded first (`fold_name`): widths as they look,
lower case, and hiragana written as katakana, so "らんち", "ﾗﾝﾁ" and "ランチ" are one word.

Latin phrases match whole words: "kos" is not found in "kosmetik". A listed phrase may
also take a plural "s" or "es" ("snacks", "lunches"). Japanese has no spaces, so a phrase
with any other letter is found anywhere in the name, with no tokenizer.

When several phrases match, the longest wins, then the one first in the name. One
refinement: the thing bought comes before "at", "di" or "ke" in English and Indonesian
("taksi ke rumah sakit", "coffee at the gas station"), and after の in Japanese
("映画館のポップコーン"). That part, the head, is searched first; the whole name only
when the head matches nothing.
"""

import re
from dataclasses import dataclass
from typing import Final

from ava.parsing.widths import fold_widths

HIRAGANA_TO_KATAKANA: Final = 0x60  # ぁ (U+3041) and ァ (U+30A1) are this far apart
_HIRAGANA: Final = re.compile("[\u3041-\u3096]")
_LATIN_PHRASE: Final = re.compile(r"[a-z0-9 .&'+-]+")
# Digits may touch a word: "pertamax92", "beras5kg".
_LETTER: Final = re.compile(r"[a-z]")
MIN_PLURAL_STEM = 3  # "bus" -> "buses", but no "mis" from "mi"
PLURAL_ENDINGS: Final = ("es", "s")
# Words that say where or for whom, not what: the thing comes before them.
PLACE_WORDS: Final = frozenset("at to from for in di ke dari buat untuk".split())
# "AのB" is B of A, so B is the thing. Only の between two letters that aren't hiragana:
# "のり弁" starts with one and is a single word.
_JAPANESE_OF: Final = re.compile("(?<=[^\u3041-\u3096\\s])の(?=[^\u3041-\u3096\\s])")


def _as_katakana(letter: re.Match[str]) -> str:
    return chr(ord(letter.group()) + HIRAGANA_TO_KATAKANA)


def fold_name(text: str) -> str:
    """The text as the lists compare it: widths folded, lower case, one space between words,
    hiragana as katakana."""
    spaced = " ".join(fold_widths(text).lower().split())
    return _HIRAGANA.sub(_as_katakana, spaced)


def is_latin(phrase: str) -> bool:
    """A phrase written only in plain letters, digits and a few joiners, matched by word."""
    return _LATIN_PHRASE.fullmatch(phrase) is not None


def _is_letter_at(text: str, position: int) -> bool:
    return 0 <= position < len(text) and _LETTER.match(text[position]) is not None


def _word_end(text: str, start: int, phrase: str) -> int | None:
    """Where the phrase found at `start` ends as a whole word, plural ending included; None
    when it runs on into a longer word."""
    end = start + len(phrase)
    if not _is_letter_at(text, end):
        return end
    if len(phrase) < MIN_PLURAL_STEM:
        return None
    for ending in PLURAL_ENDINGS:
        if text.startswith(ending, end) and not _is_letter_at(text, end + len(ending)):
            return end + len(ending)
    return None


def first_place(text: str, phrase: str) -> int | None:
    """Where the (folded) phrase first appears in the (folded) text; None if it doesn't."""
    start = text.find(phrase)
    while start != -1:
        if not is_latin(phrase):
            return start
        if not _is_letter_at(text, start - 1) and _word_end(text, start, phrase) is not None:
            return start
        start = text.find(phrase, start + 1)
    return None


@dataclass(frozen=True)
class Match:
    phrase: str
    start: int


def best_match(text: str, phrases: frozenset[str] | set[str]) -> str | None:
    """The longest listed phrase in the folded text, then the first; None when none is."""
    best: Match | None = None
    for phrase in phrases:
        start = first_place(text, phrase)
        if start is None:
            continue
        if best is None or (len(phrase), -start) > (len(best.phrase), -best.start):
            best = Match(phrase, start)
    return None if best is None else best.phrase


def head_of(name: str) -> str | None:
    """The part of a name that says what was bought, folded; None when the whole name does.

    English and Indonesian: the words before the first place word that has words before
    it. Japanese: what follows the last の between two words."""
    widths_folded = " ".join(fold_widths(name).lower().split())
    parts = _JAPANESE_OF.split(widths_folded)
    if len(parts) > 1:
        return fold_name(parts[-1])
    words = widths_folded.split(" ")
    for position, word in enumerate(words):
        if position > 0 and word in PLACE_WORDS:
            return fold_name(" ".join(words[:position]))
    return None


def phrase_in_name(name: str, phrases: frozenset[str] | set[str]) -> str | None:
    """The listed phrase that best says what the name is: the head first, then all of it."""
    head = head_of(name)
    if head:
        found = best_match(head, phrases)
        if found is not None:
            return found
    return best_match(fold_name(name), phrases)
