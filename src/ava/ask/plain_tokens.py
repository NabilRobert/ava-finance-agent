"""Splits a question into the words of D125's tables, or finds one it doesn't know.

The whole question must be read: every piece of it is a known phrase (ask/plain_words.py),
a number, or punctuation and spaces. Anything else, and `tokens_of` returns None, which
sends the question on to the agent. Latin phrases match as whole words (with -ku, -mu or
-nya after, as Indonesian adds them), Japanese ones anywhere; the longest match wins, so
"bulan ini" is one period, not a stray "bulan".
"""

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final, Literal

from ava.ask import plain_words as words

LATIN_SUFFIXES = ("nya", "ku", "mu")  # "pengeluaranku", "sisanya"
# What may end a name in an entry and leave it the same word: the suffixes, and the doubling
# mark ("Kopi2"). A recipe's names match with these (ask/recipes/run.py), nothing longer.
NAME_ENDINGS: Final = (*LATIN_SUFFIXES, "2")
POSSESSIVE = "'s"  # "today's spending" asks what "today" does
CURLY_APOSTROPHE = "\u2019"  # phones type "today\u2019s"; NFKC leaves it as it is
JAPANESE_MONTH = "月"
JAPANESE_YEAR = "年"


type Role = Literal[
    "measure", "period", "month", "year", "count", "category", "category_word", "business",
    "how_much", "money", "list", "total", "filler", "ambiguous",
    # Only in the plan reader's own lexicon (parsing/plan_questions.py, D147):
    "plan_topic", "plan_word", "plan_unit", "plan_length", "plan_no", "plan_follow_up",
    "plan_thing", "plan_asking", "plan_part", "plan_choosing",
    # Only in the holdings reader's own lexicon (ask/holdings_reader.py, D155):
    "holding", "holdings_word", "owed", "net_worth", "biggest",
    # Only in the recipe reader's own lexicon (ask/recipes/reading_words.py, D155):
    "asks_last", "asks_when", "asks_count", "every_date", "joiner", "changer", "elsewhere",
    "maybe_measure",  # a measure only beside an asking word: "habis" is also "ran out"
    # Made by pieces_of only: a word no table knows, and a mark between words.
    "unknown", "break",
]  # fmt: skip


@dataclass(frozen=True)
class Token:
    """One recognised piece: its role, and its value in that role (a measure or period word,
    a month or year number, a count, a category's name; empty for the rest)."""

    role: Role
    value: str | int = ""
    is_plural: bool = False  # "expenses": the biggest several, not the one


type Lexicon = dict[str, Token]


def _static_lexicon() -> Lexicon:
    lexicon: Lexicon = {}
    for measure, phrases in words.MEASURES.items():
        lexicon.update({phrase: Token("measure", measure) for phrase in phrases})
    lexicon.update({phrase: Token("measure", "spending", True) for phrase in words.PLURALS})
    for period, phrases in words.PERIOD_WORDS.items():
        lexicon.update({phrase: Token("period", period) for phrase in phrases})
    lexicon.update({name: Token("month", number) for name, number in words.MONTH_NAMES.items()})
    lexicon.update({name: Token("count", number) for name, number in words.COUNT_WORDS.items()})
    for category, phrases in words.CATEGORY_NAMES.items():
        lexicon.update({phrase: Token("category", category) for phrase in phrases})
    lexicon.update({phrase: Token("category_word") for phrase in words.CATEGORY_WORDS})
    lexicon.update({phrase: Token("business") for phrase in words.BUSINESS_WORDS})
    lexicon.update({phrase: Token("how_much") for phrase in words.HOW_MUCH})
    lexicon.update({phrase: Token("money") for phrase in words.MONEY_WORDS})
    lexicon.update({phrase: Token("list") for phrase in words.LIST_WORDS})
    lexicon.update({phrase: Token("total") for phrase in words.TOTAL_WORDS})
    lexicon.update({phrase: Token("ambiguous") for phrase in words.AMBIGUOUS})
    lexicon.update({phrase: Token("filler") for phrase in words.FILLERS})
    return lexicon


STATIC_LEXICON = _static_lexicon()


def lexicon_with(own_categories: Iterable[str], base: Lexicon = STATIC_LEXICON) -> Lexicon:
    """The tables (or another reader's `base`) plus the person's own category names. A name
    that is already a word of another role ("Bulan" as a category) becomes ambiguous: no
    answer rather than a guess."""
    lexicon = dict(base)
    for name in own_categories:
        phrase = " ".join(normalized(name).split())
        if not phrase:
            continue
        known = lexicon.get(phrase)
        own = Token("category", name)
        lexicon[phrase] = own if known is None or known == own else Token("ambiguous")
    return lexicon


def normalized(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold().replace(CURLY_APOSTROPHE, "'")


def _is_latin(character: str) -> bool:
    return (character.isascii() and character.isalnum()) or "à" <= character <= "ɏ"


def _is_gap(character: str) -> bool:
    """Spaces, punctuation and symbols: nothing to read. The apostrophe is kept, since it
    is part of "what's"."""
    return character != "'" and unicodedata.category(character)[0] in "ZPS"


def _latin_end(text: str, end: int) -> int | None:
    """Where a Latin phrase ending at `end` really ends, allowing a suffix; None if the word
    goes on ("top" inside "topup")."""
    if text.startswith(POSSESSIVE, end):
        end += len(POSSESSIVE)
    if end == len(text) or not _is_latin(text[end]):
        return end
    for suffix in LATIN_SUFFIXES:
        after = end + len(suffix)
        if text.startswith(suffix, end) and (after == len(text) or not _is_latin(text[after])):
            return after
    return None


def _phrase_at(text: str, start: int, lexicon: Lexicon) -> tuple[Token, int] | None:
    """The longest known phrase starting at `start`, and where it ends."""
    best: tuple[Token, int] | None = None
    if start > 0 and _is_latin(text[start]) and _is_latin(text[start - 1]):
        return None  # mid-word
    for phrase, token in lexicon.items():
        if not text.startswith(phrase, start):
            continue
        end = start + len(phrase)
        if _is_latin(phrase[-1]):
            found_end = _latin_end(text, end)
            if found_end is None:
                continue
            end = found_end
        if best is None or end > best[1]:
            best = (token, end)
    return best


def _japanese_date_part(number: int, text: str, end: int) -> tuple[Token, int] | None:
    """ "12月" is a month and "2026年" a year, as Japanese writes them."""
    if text.startswith(JAPANESE_MONTH, end):
        return Token("month", number), end + 1
    if text.startswith(JAPANESE_YEAR, end):
        return Token("year", number), end + 1
    return None


def _year_or_count(number: int, text: str, end: int) -> tuple[Token, int] | None:
    """A year in bounds, else a count ("5", "3つ"); digits glued to letters are neither
    ("25rb", "3rd")."""
    if words.EARLIEST_YEAR <= number <= words.LATEST_YEAR:
        return Token("year", number), end
    for counter in words.COUNTERS:
        if text.startswith(counter, end):
            return Token("count", number), end + len(counter)
    if end < len(text) and _is_latin(text[end]):
        return None
    return Token("count", number), end


def _number_at(text: str, start: int) -> tuple[Token, int] | None:
    """The digits at `start` as a month, year or count; None if there are none."""
    end = start
    # isdecimal, not isdigit: "᧚" is a digit int() can't read, and failed the question.
    while end < len(text) and text[end].isdecimal():
        end += 1
    if end == start:
        return None
    number = int(text[start:end])
    return _japanese_date_part(number, text, end) or _year_or_count(number, text, end)


def _unknown_at(text: str, start: int) -> tuple[Token, int]:
    """The word no table knows at `start`: a Latin word whole, or one other character."""
    end = start + 1
    if _is_latin(text[start]):
        while end < len(text) and (_is_latin(text[end]) or text[end] == "'"):
            end += 1
    return Token("unknown", text[start:end]), end


def pieces_of(question: str, lexicon: Lexicon = STATIC_LEXICON) -> list[Token]:
    """Every piece of the question in order, fillers too. A word no table knows is an
    "unknown" token holding the word, and a punctuation mark a "break", so a reader can
    take unknown words as a name and tell "grab, gojek" from "grab gojek"."""
    text = " ".join(normalized(question).split())
    found: list[Token] = []
    position = 0
    while position < len(text):
        character = text[position]
        if _is_gap(character):
            if unicodedata.category(character)[0] == "P":
                found.append(Token("break"))
            position += 1
            continue
        read = _number_at(text, position) or _phrase_at(text, position, lexicon)
        token, position = read or _unknown_at(text, position)
        found.append(token)
    return found


def tokens_of(question: str, lexicon: Lexicon = STATIC_LEXICON) -> list[Token] | None:
    """Every piece of the question as a known token, fillers left out; None if any piece is
    unknown."""
    pieces = pieces_of(question, lexicon)
    if any(piece.role == "unknown" for piece in pieces):
        return None
    return [piece for piece in pieces if piece.role not in ("filler", "break")]
