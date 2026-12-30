"""Saving tips answered by code (D156 part 2): "gimana biar hemat", "aku harus kurangin
apa", "saran biar ga boros", "how can i save more".

The router asks `asks_for_saving_tips`. The ask's clause and every clause after it are read
whole, so "tips hemat baterai" is no money question at all. A clause before it may say
anything: why they ask, how they feel, who they are ("aku anak kos, tips ngirit dong", fix
5). A goal, an amount, another period or another question anywhere ("biar bisa nabung 5jt
buat nikah") still sends the message to the model (guards.txt). Then answer_by_code (ask/routes.py)
calls `answer_saving_tips`, which runs the plain answers' own entries search for this month
(last month when this one has little noted yet), notes what it found for the answer's check,
and has saving_tips_reply.py write the tips. No model is called.
"""

import re
from collections.abc import Sequence
from datetime import date
from typing import Final, Literal

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.chat_memory import RememberedTurn
from ava.ask.phrase_matching import has_phrase, phrase_table
from ava.ask.plain_periods import Period, period_of_word
from ava.ask.plain_tokens import normalized
from ava.ask.role_words import BLANK, RoleFile, load_phrases, phrase_lines, read_roles, spaced
from ava.ask.saving_tips_reply import WORDS, LinePicker, Spending, write_tips
from ava.ask.tools import AskDeps, note_found
from ava.database.owner_scope import scope_to
from ava.entries.biggest_by_currency import find_biggest_in_each_currency
from ava.entries.search import EntryQuery, EntrySearch, find_entries
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, StepKind
from ava.parsing.amount import clean_text, find_amounts
from ava.parsing.keywords import DEFAULT_SPENDING_CATEGORY

type TipsRole = Literal["saves", "cuts", "asks", "fillers", "around"]

# around: why they ask, how they feel, who they are, politeness (fix 5); they change nothing.
ROLES: Final[tuple[TipsRole, ...]] = ("saves", "cuts", "asks", "fillers", "around")
PHRASES: Final = load_phrases(
    WORDS,
    [
        RoleFile[TipsRole]((language, f"{role}.txt"), role)
        for language in ("id", "en")
        for role in ROLES
    ],
)
WANTS: Final[frozenset[TipsRole]] = frozenset({"saves", "cuts"})
ASKING: Final[frozenset[TipsRole]] = frozenset({"saves", "cuts", "asks"})
GUARDS: Final = phrase_table(
    tuple(
        spaced(phrase)
        for language in ("id", "en")
        for phrase in phrase_lines(WORDS, (language, "guards.txt"))
    )
)
# Where one clause ends and the next begins: a mark, or a word that starts a new thought.
CLAUSE_BREAK: Final = re.compile(r"[,.;:!?\n]+|\s(?:tapi|terus|jadi|but|so)\s")
ANY_WORD: Final = re.compile(r"\w")
DIGIT: Final = re.compile(r"\d")
# Fewer spending entries than this, and the month is too new to say what is biggest: the
# answer uses last month, if it has more.
FEW_ENTRIES: Final = 5
OTHER_NAMES: Final = 3  # Lainnya's biggest entries named in its line


def asks_for_saving_tips(text: str) -> bool:
    """Whether `text` only asks how to save or what to cut, with nothing but context around."""
    plain = normalized(text)
    if DIGIT.search(plain) or has_phrase(GUARDS, plain):
        return False  # an amount, a goal, another period or question: the model's
    found: set[TipsRole] = set()
    for clause in CLAUSE_BREAK.split(plain):
        roles, rest = read_roles(clause, PHRASES)
        if not found and not roles & ASKING:
            continue  # context before the ask: why, how they feel, who they are
        if ANY_WORD.search(rest):
            # a word the ask doesn't explain, in its clause or after it: "tips hemat
            # baterai", "what should i cut first, the cake or the bread"
            return False
        found |= roles
    return bool(found & WANTS) and ("asks" in found or "cuts" in found)


def asks_for_saving_tips_beside_an_amount(text: str) -> bool:
    """Whether `text` asks for the tips once its amounts are taken out, "gimana biar hemat
    500rb" (fix 6). Never tips: an amount is the model's to answer. But it is no entry
    either, so the draft route sends it on to Ask."""
    cleaned = clean_text(text)
    found = find_amounts(cleaned)
    if not found:
        return False
    rest = cleaned
    for amount in reversed(found):  # from the end, so earlier spans keep their place
        rest = rest[: amount.start] + BLANK + rest[amount.end :]
    return asks_for_saving_tips(rest)


async def answer_saving_tips(deps: AskDeps, earlier: Sequence[RememberedTurn], today: date) -> str:
    """The tips, from this month's spending or else last month's."""
    async with deps.engine.connect() as connection:
        await scope_to(connection, deps.owner)
        with deps.recorder.step(StepKind.FIND_ENTRIES):
            found, period, is_last_month = await _month_spent(connection, deps.owner, today)
            other_names = await _other_names(connection, deps.owner, period, found)
    note_found(deps, found)
    shown_before = earlier[-1].answer if earlier else ""
    picker = LinePicker(today.toordinal(), shown_before)
    per_currency = found.category_totals.get(EntryDirection.SPENDING, {})
    return write_tips(Spending(per_currency, other_names, is_last_month), deps.language, picker)


async def _month_spent(
    connection: AsyncConnection, owner: Owner, today: date
) -> tuple[EntrySearch, Period, bool]:
    """This month's spending totals, or last month's when this one has little noted yet."""
    this_month = period_of_word("this_month", today)
    found = await _spent_in(connection, owner, this_month)
    if found.entry_count >= FEW_ENTRIES:
        return found, this_month, False
    last_month = period_of_word("last_month", today)
    before = await _spent_in(connection, owner, last_month)
    if before.entry_count > found.entry_count:
        return before, last_month, True
    return found, this_month, False


async def _spent_in(connection: AsyncConnection, owner: Owner, period: Period) -> EntrySearch:
    """Totals only: no entries are listed, so the answer cites none and states only totals."""
    query = EntryQuery(period.first, period.last, direction=EntryDirection.SPENDING)
    return await find_entries(connection, owner, query, limit=0)


async def _other_names(
    connection: AsyncConnection, owner: Owner, period: Period, found: EntrySearch
) -> dict[str, list[str]]:
    """Per currency, the names of Lainnya's biggest entries. A name with a digit in it is
    left out: its number would read as a figure the answer's check can't find."""
    spent = found.category_totals.get(EntryDirection.SPENDING, {})
    if not any(DEFAULT_SPENDING_CATEGORY in totals for totals in spent.values()):
        return {}
    query = EntryQuery(
        period.first,
        period.last,
        category=DEFAULT_SPENDING_CATEGORY,
        direction=EntryDirection.SPENDING,
        biggest_first=True,
    )
    biggest = await find_biggest_in_each_currency(connection, owner, query, OTHER_NAMES)
    names: dict[str, list[str]] = {}
    for row in biggest.rows:
        name = str(row["transaction_name"])
        listed = names.setdefault(str(row["currency"]), [])
        if not DIGIT.search(name) and name not in listed:
            listed.append(name)
    return names
