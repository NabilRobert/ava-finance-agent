"""The recipe reader's lexicon (D155): D125's tables, the word files in ask/recipes/words/,
and the holdings words, each phrase with one role.

D125's words keep their meaning (a measure, a period, a category, a filler); the word files
add the roles a recipe needs (the last time, how many times, every date, "and" between two
names) and the words that change what is asked, which send the question to the AI. A
holdings word ("emas", "utang") is another topic: holdings are answered by their own
reader, never as entries named "emas".
"""

from collections.abc import Iterable
from importlib.resources import files
from typing import Final

from ava.ask.holdings_reader import HOLDINGS_LEXICON
from ava.ask.plain_tokens import STATIC_LEXICON, Lexicon, Role, Token, lexicon_with, normalized
from ava.ask.rolling_periods import ROLLING_PERIODS

WORDS: Final = files("ava.ask.recipes.words")
LANGUAGES: Final = ("id", "en")  # Indonesian first; Japanese is off (D154)
NOTE_MARK: Final = "#"
NAME_SEPARATOR: Final = ","
COMPARING: Final = "compare"  # the value of a changer that compares two periods
# Changers that recipes/compare_pieces.py reads in a comparison, each in one place only.
# "naik", "go up": compares, and with one period alone means the one before (reading_compare).
COMPARE_RISE: Final = "compare_rise"
# "up", "rose": a rise only at the end; elsewhere part of a name ("make up"), as bug 219.
COMPARE_RISE_END: Final = "compare_rise_end"
# "naik", "turun": a rise, but never right before a name ("anak naik grab"), as bug 223.
COMPARE_RISE_VERB: Final = "compare_rise_verb"
COMPARE_TAIL: Final = "compare_tail"  # "ga", "or not": at the end or after a comparing word
COMPARE_LINK: Final = "compare_link"  # "lebih dari": compares right before a period
COMPARE_FROM: Final = "compare_from"  # "from": joins a comparing word before it, nothing alone
COMPARE_BETWEEN: Final = "compare_between"  # "antara": before a period, beside a comparing word
COMPARE_SPENDING: Final = "compare_spending"  # "lebih boros": compares, and means spending
# Changers that recipes/reading_where.py reads: "kenapa aku boros", "habis ke mana".
WHY: Final = "why"
WHERE_WENT: Final = "where_went"
SPENT_MORE: Final = "spent_more"
SPENT_HIGH: Final = "spent_high"  # "gede banget": rose only beside a spending or money word
WHERE_AT: Final = "where_at"  # "di mana", "where": beside a rise, or money going
FAST: Final = "fast"  # "cepet": beside money running out
GONE: Final = "gone"  # "going", "running out": money leaving
DAY_SAID: Final = "day_said"  # "padahal baru tanggal": today's day number follows
ROLE_FILES: Final[dict[str, Token]] = {
    "asks_last": Token("asks_last"),
    "asks_when": Token("asks_when"),
    "asks_count": Token("asks_count"),
    "every_date": Token("every_date"),
    "joiner": Token("joiner"),
    "changer": Token("changer"),
    # A changer to every reader but recipes/reading_compare.py, which reads it between periods.
    "compare": Token("changer", COMPARING),
    "compare_rise": Token("changer", COMPARE_RISE),
    "compare_rise_end": Token("changer", COMPARE_RISE_END),
    "compare_rise_verb": Token("changer", COMPARE_RISE_VERB),
    "compare_tail": Token("changer", COMPARE_TAIL),
    "compare_link": Token("changer", COMPARE_LINK),
    "compare_from": Token("changer", COMPARE_FROM),
    "compare_between": Token("changer", COMPARE_BETWEEN),
    "compare_spending": Token("changer", COMPARE_SPENDING),
    "why": Token("changer", WHY),
    "where_went": Token("changer", WHERE_WENT),
    "spent_more": Token("changer", SPENT_MORE),
    "spent_high": Token("changer", SPENT_HIGH),
    "where_at": Token("changer", WHERE_AT),
    "fast": Token("changer", FAST),
    "gone": Token("changer", GONE),
    "day_said": Token("changer", DAY_SAID),
    # Changers too, but recipes/reading_ratio.py reads them: a share, its "dari", an average
    # and its unit.
    "share": Token("changer", "share"),
    "share_of": Token("changer", "share_of"),
    "average": Token("changer", "average"),
    "per_day": Token("changer", "per_day"),
    "per_week": Token("changer", "per_week"),
    "per_month": Token("changer", "per_month"),
    "elsewhere": Token("elsewhere"),
    "spending": Token("measure", "spending"),
    "income": Token("measure", "income"),
    "fillers": Token("filler"),
}
# Words with a second meaning ("kopi habis": the coffee ran out). They decide nothing alone,
# so they replace D125's meaning here, and reading.py counts them only beside an asking word.
TWO_MEANING_FILES: Final[dict[str, Token]] = {
    "maybe_spending": Token("maybe_measure", "spending"),
    "maybe_income": Token("maybe_measure", "income"),
    # D125's "where did my money go" is by category there, and where it went here (bug 216).
    "where_went_d125": Token("changer", WHERE_WENT),
}
# "belanja" is D125's ambiguous word: the Belanja category, or any spending. The recipe
# reader keeps both readings, carried in the token's value, and answers only if they agree.
SPENDING_OR_CATEGORY: Final[dict[str, Token]] = {
    "belanja": Token("ambiguous", "Belanja"),
    "belanjaan": Token("ambiguous", "Belanja"),
}
# The holdings reader's roles that name another topic; its other words are D125's own.
HOLDINGS_ROLES: Final[frozenset[Role]] = frozenset(
    {"holding", "holdings_word", "owed", "net_worth"}
)


def _lines(path_parts: Iterable[str]) -> list[str]:
    path = WORDS.joinpath(*path_parts)
    read = (" ".join(normalized(line).split()) for line in path.read_text().splitlines())
    return [line for line in read if line and not line.startswith(NOTE_MARK)]


def _add(lexicon: Lexicon, phrase: str, token: Token, where: str) -> None:
    """One phrase, one meaning: a phrase given two is a mistake in the word files."""
    known = lexicon.get(phrase)
    if known is not None and known != token:
        raise ValueError(f"{where}: {phrase!r} is already {known}; keep one meaning")
    lexicon[phrase] = token


def _lexicon() -> Lexicon:
    lexicon = {**STATIC_LEXICON, **SPENDING_OR_CATEGORY}
    for language in LANGUAGES:
        for role, token in TWO_MEANING_FILES.items():
            for phrase in _lines((language, f"{role}.txt")):
                lexicon[phrase] = token  # over D125's meaning, on purpose
    for language in LANGUAGES:
        for role, token in ROLE_FILES.items():
            for phrase in _lines((language, f"{role}.txt")):
                _add(lexicon, phrase, token, f"words/{language}/{role}.txt")
    for phrase in ROLLING_PERIODS:  # the last seven days: no period reads that yet
        _add(lexicon, phrase, Token("changer"), "ask/rolling_periods.py")
    for phrase, token in HOLDINGS_LEXICON.items():
        if token.role in HOLDINGS_ROLES and phrase not in lexicon:
            lexicon[phrase] = Token("elsewhere")
    return lexicon


def _name_groups() -> dict[str, tuple[str, ...]]:
    groups: dict[str, tuple[str, ...]] = {}
    for line in _lines(("names.txt",)):
        group = tuple(name.strip() for name in line.split(NAME_SEPARATOR) if name.strip())
        for name in group:
            if name in groups:
                raise ValueError(f"words/names.txt: {name!r} is in two groups; keep one")
            groups[name] = group
    return groups


def _longest_first(file_name: str) -> tuple[str, ...]:
    """A word file's phrases in every language, the longest first ("and what about" before
    "and"), for taking phrases off a question."""
    phrases = {line for language in LANGUAGES for line in _lines((language, file_name))}
    return tuple(sorted(phrases, key=len, reverse=True))


def _every_date_replies() -> frozenset[str]:
    return frozenset(line for language in LANGUAGES for line in _lines((language, "all.txt")))


RECIPE_LEXICON: Final = _lexicon()
NAME_GROUPS: Final = _name_groups()
# The replies to an answer's offer of every date ("semua"), read whole, marks left out.
EVERY_DATE_REPLIES: Final = _every_date_replies()
# What a follow-up may start with (recipes/follow_ups.py), the longest first.
FOLLOW_UP_OPENERS: Final = _longest_first("follow_up_openers.txt")
# Small talk the second look leaves out (recipes/second_look.py), the longest first.
SMALL_TALK: Final = _longest_first("small_talk.txt")


def recipe_lexicon(own_categories: Iterable[str]) -> Lexicon:
    """The lexicon with the owner's own categories, as D125 adds them (lexicon_with)."""
    return lexicon_with(own_categories, RECIPE_LEXICON)


def names_for(name: str) -> tuple[str, ...]:
    """The name and the others of its group: "kopi" gives ("kopi", "coffee")."""
    return NAME_GROUPS.get(name, (name,))
