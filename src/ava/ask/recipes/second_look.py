"""The second look (D155): once, only when the first reading gave nothing, the question is
read again with more seen than the first time. The same reader run twice says the same, so
the second look first rewrites the question, then answer.py reads the rewrite.

1. Small talk that carries nothing ("eh min mau nanya dong", "btw") is left out, from
   words/*/small_talk.txt.
2. A word the reader doesn't know is kept if it is in the person's own entry names or
   categories: it is that name. With -nya, -ku or -mu on one ("kopinya", "bensinku"), it is
   read as that word, and the answer says so.
3. Any other unknown word must be one slip (spelling.py) from exactly one word: a word the
   reader knows, a name of a name group, or a word of the person's entries. "kpoi" is read
   as "kopi", and the answer says so. Never for a word of three letters or fewer, and never
   near a word that changes the meaning ("tanpa", "selain", "dan"): then, or with two
   words to choose from, or none, code isn't sure and the AI answers.
"""

import re
from dataclasses import dataclass
from functools import cache
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.plain_tokens import LATIN_SUFFIXES, Lexicon, Role, normalized, pieces_of
from ava.ask.recipes.reading import RecipeAsked
from ava.ask.recipes.reading_words import NAME_GROUPS, SMALL_TALK, recipe_lexicon
from ava.ask.recipes.spelling import words_one_slip_from
from ava.content.tables import ledger_entries
from ava.entries.search import owned_by
from ava.metadata.records import Owner

SHORTEST_CORRECTED: Final = 4  # "kpi" could be many words: three letters or fewer stay
# A slip into or out of these changes what is asked, so near one, code isn't sure.
MEANING_ROLES: Final[frozenset[Role]] = frozenset({"changer", "elsewhere", "joiner"})
# The person's newest entry names looked at: enough for a person's own words, and a bound
# on one query's size for someone with years of entries.
MOST_NAMES: Final = 2000
WORD_GAPS: Final = re.compile(r"[\W_]+")
SMALL_TALK_FOUND: Final = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(phrase) for phrase in SMALL_TALK) + r")(?!\w)"
)


@dataclass(frozen=True)
class SecondLook:
    """The question as read the second time, and each word read as another: (read, written)."""

    question: str
    corrected: tuple[tuple[str, str], ...]


async def own_words(connection: AsyncConnection, owner: Owner) -> frozenset[str]:
    """The words of the owner's newest entry names and of their entries' categories."""
    newest_names = (
        select(ledger_entries.c.transaction_name, ledger_entries.c.category)
        .where(owned_by(owner))
        .group_by(ledger_entries.c.transaction_name, ledger_entries.c.category)
        .order_by(func.max(ledger_entries.c.occurred_on).desc())
        .limit(MOST_NAMES)
    )
    found: set[str] = set()
    for name, category in (await connection.execute(newest_names)).all():
        found.update(_words(str(name)))
        found.update(_words(str(category or "")))
    return frozenset(found)


def _words(text: str) -> list[str]:
    return [word for word in WORD_GAPS.split(normalized(text)) if word]


def _without_small_talk(text: str) -> str:
    """Read left to right, the longest phrase at each place: "mau nanya dong" loses "mau
    nanya", not "nanya dong" leaving "mau"."""
    return " ".join(SMALL_TALK_FOUND.sub(" ", text).split())


@dataclass(frozen=True)
class ReaderWords:
    """What the reader knows, as single words: every word of its phrases and the name
    groups (known), and the words that belong only to phrases that change the meaning."""

    lexicon: Lexicon
    known: frozenset[str]
    meaning: frozenset[str]


@cache
def _reader_words(own_categories: tuple[str, ...]) -> ReaderWords:
    """Worked out once per set of categories, as a lexicon is fixed. A word of "bulan lalu"
    is known ("llau" is "lalu"); "lebih" of "lebih banyak" only changes the meaning, but
    "bulan" of "per bulan" is a period word too, so a slip near it may be read."""
    lexicon = recipe_lexicon(own_categories)
    plain: set[str] = set(NAME_GROUPS)
    meaning: set[str] = set()
    single_meaning: set[str] = set()
    for phrase, token in lexicon.items():
        words = [word for word in phrase.split(" ") if word.isalpha()]
        is_meaning = token.role in MEANING_ROLES
        (meaning if is_meaning else plain).update(words)
        if is_meaning and " " not in phrase:
            single_meaning.add(phrase)
    known = frozenset(plain | meaning)
    return ReaderWords(lexicon, known, frozenset(single_meaning | (meaning - plain)))


def _one_sense(candidates: frozenset[str], reader: ReaderWords, own: frozenset[str]) -> str | None:
    """The word, when every candidate is a spelling of the same reader word ("berapa" and
    "brapa"); None when they mean different things or any is a name."""
    senses = {reader.lexicon.get(word) for word in candidates}
    is_names = any(word in own or word in NAME_GROUPS for word in candidates)
    if is_names or None in senses or len(senses) != 1:
        return None
    return min(candidates)


def _own_without_ending(word: str, own: frozenset[str]) -> str | None:
    """One of the person's own words with an ending on it: "kopinya" when they noted "kopi".
    A stem as short as a slip is never read: "buku" is a book, not "bu" of "Warung Bu Siti"
    with "-ku" (bug 220)."""
    for ending in LATIN_SUFFIXES:
        stem = word.removesuffix(ending)
        if stem != word and len(stem) >= SHORTEST_CORRECTED and stem in own:
            return stem
    return None


def _read_as(word: str, reader: ReaderWords, own: frozenset[str]) -> str | None:
    """The one word an unknown word is read as; None when code isn't sure."""
    if not word.isalpha() or len(word) < SHORTEST_CORRECTED:
        return None
    if words_one_slip_from(word, reader.meaning):
        return None  # near a word that changes the meaning, even with an ending on it
    stem = _own_without_ending(word, own)
    if stem is not None:
        return stem
    candidates = words_one_slip_from(word, reader.known | own)
    if len(candidates) == 1:
        return next(iter(candidates))
    return _one_sense(candidates, reader, own) if candidates else None


def may_look_again(question: str, asked: RecipeAsked) -> bool:
    """Whether a second look could see anything: a word the reader doesn't know. Read with
    no query, so a question with none costs none. Small talk needs no check of its own: it
    holds no word with a meaning (a test keeps it so), so it is fillers the first look
    already read, or it holds an unknown word."""
    reader = _reader_words(tuple(asked.own_categories))
    return any(
        piece.role == "unknown" and str(piece.value) not in NAME_GROUPS
        for piece in pieces_of(" ".join(normalized(question).split()), reader.lexicon)
    )


def second_look(question: str, asked: RecipeAsked, words: frozenset[str]) -> SecondLook | None:
    """The question rewritten for a second reading; None when nothing new can be seen or a
    word is still unknown."""
    first = " ".join(normalized(question).split())
    text = _without_small_talk(first)
    reader = _reader_words(tuple(asked.own_categories))
    corrected: list[tuple[str, str]] = []
    for piece in pieces_of(text, reader.lexicon):
        word = str(piece.value)
        if piece.role != "unknown" or word in words or word in NAME_GROUPS:
            continue
        read = _read_as(word, reader, words)
        if read is None:
            return None
        corrected.append((read, word))
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", read, text)
    if text == first:
        return None
    return SecondLook(text, tuple(corrected))
