"""Saving tips answered by code (D156 part 2): "gimana biar hemat", "aku harus kurangin
apa", "saran biar ga boros", "how can i save more".

The router asks `asks_for_saving_tips`: only a message read whole gets the tips, so one with
a goal, an amount or a date in it ("biar bisa nabung 5jt buat nikah") still goes to the model,
and "tips hemat baterai" is no money question at all. Then answer_by_code (ask/routes.py)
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
from ava.ask.plain_periods import Period, period_of_word
from ava.ask.plain_tokens import normalized
from ava.ask.role_words import RoleFile, load_phrases, read_roles
from ava.ask.saving_tips_reply import WORDS, LinePicker, Spending, write_tips
from ava.ask.tools import AskDeps, note_found
from ava.database.owner_scope import scope_to
from ava.entries.biggest_by_currency import find_biggest_in_each_currency
from ava.entries.search import EntryQuery, EntrySearch, find_entries
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, StepKind
from ava.parsing.keywords import DEFAULT_SPENDING_CATEGORY

type TipsRole = Literal["saves", "cuts", "asks", "fillers"]

ROLES: Final[tuple[TipsRole, ...]] = ("saves", "cuts", "asks", "fillers")
PHRASES: Final = load_phrases(
    WORDS,
    [
        RoleFile[TipsRole]((language, f"{role}.txt"), role)
        for language in ("id", "en")
        for role in ROLES
    ],
)
WANTS: Final[frozenset[TipsRole]] = frozenset({"saves", "cuts"})
ANY_WORD: Final = re.compile(r"\w")
DIGIT: Final = re.compile(r"\d")
# Fewer spending entries than this, and the month is too new to say what is biggest: the
# answer uses last month, if it has more.
FEW_ENTRIES: Final = 5
OTHER_NAMES: Final = 3  # Lainnya's biggest entries named in its line


def asks_for_saving_tips(text: str) -> bool:
    """Whether `text`, read whole, only asks how to save or what to cut."""
    roles, rest = read_roles(normalized(text), PHRASES)
    if ANY_WORD.search(rest):
        return False  # a word, a goal or an amount the tips don't answer: the model's
    return bool(roles & WANTS) and ("asks" in roles or "cuts" in roles)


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
