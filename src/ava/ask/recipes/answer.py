"""Answers an entries question by recipe (D155), when AVA_QUESTION_RECIPES_ON is set and
code is sure. ask/routes.py: answer_by_code calls it after D125's plain answer.

1. The question is read (reading.py) and each reading checked (checks.py). After an earlier
   turn, a question code can't read alone may be a follow-up (follow_ups.py): the last
   question's recipe, rebuilt from the remembered question, with one part changed. A reply
   of "semua" asks the last question again, over every date, if its period was assumed.
2. Each reading runs (run.py) on a connection scoped to the owner: own rows only, the
   business's in its chat, each currency apart. A reading whose names the owner's entries
   never hold, over every date, is dropped: an unknown word is no name of theirs.
3. The readings left must find the same entries, or code isn't sure. None left: the
   second look (second_look.py), once: small talk left out, a slip read as the one word it
   is near, and read again. It answers only if it finds entries, and says how it read a
   word. Still nothing: the AI.
   "Kenapa aku boros?", "habis ke mana?" (reading_where.py) are answered apart, by
   where_went.py: this month against the same days last month, by category.
4. What was found is noted as the entries tool notes it (citations, figures, the count),
   and the answer is written (replies.py), its table filled with real citations.
Not sure at any step: None, and the question goes on to the AI, as today.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Final

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.answer_tables import fill_table
from ava.ask.chat_memory import RememberedTurn
from ava.ask.plain_tokens import normalized
from ava.ask.recipes.blocks import RecipeRefused
from ava.ask.recipes.checks import checked
from ava.ask.recipes.compared import differences
from ava.ask.recipes.follow_ups import follow_up_readings
from ava.ask.recipes.lines import LINES
from ava.ask.recipes.ratios import averages, shares
from ava.ask.recipes.reading import Reading, RecipeAsked, read_recipes
from ava.ask.recipes.reading_compare import read_comparison
from ava.ask.recipes.reading_ratio import read_ratio
from ava.ask.recipes.reading_where import is_where_went
from ava.ask.recipes.reading_words import EVERY_DATE_REPLIES
from ava.ask.recipes.replies import Chosen, write_recipe_answer
from ava.ask.recipes.run import Counted, query_of, run_recipe
from ava.ask.recipes.second_look import SecondLook, may_look_again, own_words, second_look
from ava.ask.recipes.where_went import WhereWent, find_where_went, write_where_went
from ava.ask.tools import AskDeps, note_found
from ava.database.owner_scope import scope_to
from ava.entries.custom_categories import custom_names
from ava.entries.search import EntrySearch, find_entries
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, OwnerKind, StepKind

CODE_LANGUAGES: Final = frozenset({"id", "en"})
REPLY_MARKS: Final = " ?!.,"  # "semua?" and "semua!" are the same reply


async def _asked(connection: AsyncConnection, deps: AskDeps, has_earlier: bool) -> RecipeAsked:
    assert deps.today is not None  # answer_by_recipe returns before this without it
    spending = await custom_names(connection, deps.owner, EntryDirection.SPENDING)
    income = await custom_names(connection, deps.owner, EntryDirection.INCOME)
    is_business = deps.owner.kind == OwnerKind.BUSINESS
    return RecipeAsked(deps.today, (*spending, *income), income, is_business, has_earlier)


def readings_of(
    question: str, asked: RecipeAsked, earlier: Sequence[RememberedTurn]
) -> tuple[Reading, ...]:
    """The question's checked readings. After an earlier turn, a question code can't read
    alone may be a follow-up: the last question's readings, rebuilt as code read them then
    (with the turns before it), with one part changed. "semua" is the last one over every
    date."""
    own = checked(read_recipes(question, asked))
    own = own or read_comparison(question, asked) or read_ratio(question, asked)
    if own or not earlier:
        return own
    before = earlier[:-1]
    previous = readings_of(
        earlier[-1].question, replace(asked, has_earlier_turns=bool(before)), before
    )
    if normalized(question).strip(REPLY_MARKS) in EVERY_DATE_REPLIES:
        return tuple(reading.over_every_date() for reading in previous if reading.is_period_assumed)
    return follow_up_readings(question, asked, previous)


async def _chosen_for(connection: AsyncConnection, owner: Owner, reading: Reading) -> Chosen | None:
    """What one reading finds; None when its names are in none of the owner's entries."""
    newest_ever = replace(reading.over_every_date(), asking="last", count=1)
    try:
        ever = await run_recipe(connection, owner, newest_ever.recipe())
        if ever.found.entry_count == 0 and (reading.names or reading.category):
            return None
        counted = await run_recipe(connection, owner, reading.recipe())
        if await _leaves_out_longer_words(connection, owner, reading, counted):
            return None
        second = await _second_total(connection, owner, reading)
    except RecipeRefused:
        return None  # too many names once grouped, say: not a recipe code may run
    if reading.second_total() is not None:
        return _with_second(reading, counted, second)
    earlier = ever.found if counted.found.entry_count == 0 else None
    return Chosen(reading, counted, earlier)


def _with_second(reading: Reading, counted: Counted, second: Counted | None) -> Chosen | None:
    """A comparison or a share with its second total; None (the AI answers) when that total
    wasn't found, or a share can't be divided."""
    if second is None:
        return None
    if reading.asking == "share" and shares(reading, counted.found, second.found) is None:
        return None
    return Chosen(reading, counted, None, second)


async def _second_total(
    connection: AsyncConnection, owner: Owner, reading: Reading
) -> Counted | None:
    """A comparison's other period or a share's whole, found as the first; None for any
    other reading, or when a name there also starts a longer word left out."""
    other = reading.second_total()
    if other is None:
        return None
    counted = await run_recipe(connection, owner, other.recipe())
    if await _leaves_out_longer_words(connection, owner, other, counted):
        return None
    return counted


async def _leaves_out_longer_words(
    connection: AsyncConnection, owner: Owner, reading: Reading, counted: Counted
) -> bool:
    """Whether a name also starts a longer word of an entry the count left out: "grab" and a
    "GrabFood", "air" and an "AirAsia". Code can't tell whether the person meant it, so the
    reading is dropped and the AI answers (bug 210)."""
    if not reading.names:
        return False
    query, _ = query_of(reading.recipe())
    starts = replace(query, names_match_word_starts=True)
    wider = await find_entries(connection, owner, starts, limit=1)
    return wider.entry_count > counted.found.entry_count


def _same_entries(one: Counted, other: Counted) -> bool:
    def ids(found: EntrySearch) -> list[object]:
        return [row["entry_id"] for row in found.rows]

    return (
        one.found.totals == other.found.totals
        and one.found.entry_count == other.found.entry_count
        and ids(one.found) == ids(other.found)
    )


async def choose(
    connection: AsyncConnection, owner: Owner, readings: Sequence[Reading]
) -> Chosen | None:
    """The first reading, when every reading left finds the same entries; else None."""
    found: list[Chosen] = []
    for reading in readings:
        chosen = await _chosen_for(connection, owner, reading)
        if chosen is not None:
            found.append(chosen)
    if not found or any(not _agree(found[0], chosen) for chosen in found[1:]):
        return None
    return found[0]


def _agree(one: Chosen, other: Chosen) -> bool:
    if not _same_entries(one.counted, other.counted):
        return False
    if one.second is None or other.second is None:
        return one.second is other.second
    return _same_entries(one.second, other.second)


def _note(deps: AskDeps, found: EntrySearch) -> None:
    """Kept as the entries tool keeps it, so citations and figures are checked the same."""
    deps.retrieved_entry_ids.update(uuid.UUID(str(row["entry_id"])) for row in found.rows)
    note_found(deps, found)


@dataclass(frozen=True)
class ByRecipe:
    """The answer with its entries table filled in, and whether the second look found it
    (routes.py keeps the two apart: route recipe_second_look)."""

    text: str
    is_second_look: bool


def _may_answer(deps: AskDeps) -> bool:
    return deps.recipes_on and deps.language in CODE_LANGUAGES  # callers narrow deps.today


async def answer_where_went(
    deps: AskDeps, question: str, earlier: Sequence[RememberedTurn]
) -> ByRecipe | None:
    """Where this month's money went, when the question asks that; None otherwise, or when
    nothing was spent. Asked before D125's plain answers (routes.py), which answer their own
    "where did my money go" by category, never against last month (bug 216)."""
    if not _may_answer(deps) or deps.today is None:
        return None
    # Own categories only ever turn it down: most questions stop here, with no database trip.
    if not is_where_went(question, RecipeAsked(deps.today, has_earlier_turns=bool(earlier))):
        return None
    async with deps.engine.connect() as connection:
        await scope_to(connection, deps.owner)
        asked = await _asked(connection, deps, bool(earlier))
        if not is_where_went(question, asked):
            return None
        with deps.recorder.step(StepKind.FIND_ENTRIES):
            where = await find_where_went(connection, deps.owner, asked.today)
    return None if where is None else ByRecipe(_where_went_answer(deps, where), False)


async def answer_by_recipe(
    deps: AskDeps, question: str, earlier: Sequence[RememberedTurn]
) -> ByRecipe | None:
    """The answer, and which look found it; None when code isn't sure. Where the money went
    is answer_where_went's, asked first."""
    if not _may_answer(deps) or deps.today is None:
        return None
    async with deps.engine.connect() as connection:
        await scope_to(connection, deps.owner)
        asked = await _asked(connection, deps, bool(earlier))
        if is_where_went(question, asked):
            return None  # answer_where_went found nothing spent this month: the AI answers
        chosen, look = await _chosen_by_looking(connection, deps, (question, asked), earlier)
    if chosen is None or (look is not None and _found_nothing(chosen)):
        return None  # a second look that finds nothing is no answer, never "Rp0"
    _note(deps, chosen.counted.found)
    if chosen.second is not None:
        _note_second(deps, chosen)
    if chosen.reading.asking == "average":
        deps.totals_seen.update(averages(chosen.reading, chosen.counted.found).values())
    written = write_recipe_answer(chosen, deps.language)
    if look is not None and look.corrected:
        written = f"{written}\n\n{_read_as_line(look, deps.language)}"
    return ByRecipe(fill_table(written, chosen.counted.found.rows, deps.today), look is not None)


async def _chosen_by_looking(
    connection: AsyncConnection,
    deps: AskDeps,
    asking: tuple[str, RecipeAsked],
    earlier: Sequence[RememberedTurn],
) -> tuple[Chosen | None, SecondLook | None]:
    """What the first look finds; when it leaves nothing to answer (no reading, or none
    whose names the owner ever noted), what the second look finds, once. A step is recorded
    only for a search code runs: a question it can't read costs no query and no step."""
    question, asked = asking
    first = readings_of(question, asked, earlier)
    if first:
        with deps.recorder.step(StepKind.FIND_ENTRIES):
            chosen = await choose(connection, deps.owner, first)
        if chosen is not None:
            return chosen, None
    if not may_look_again(question, asked):
        return None, None
    look = second_look(question, asked, await own_words(connection, deps.owner))
    readings = () if look is None else readings_of(look.question, asked, earlier)
    if look is None or not readings:
        return None, None
    with deps.recorder.step(StepKind.FIND_ENTRIES, attempt=2):
        return await choose(connection, deps.owner, readings), look


def _where_went_answer(deps: AskDeps, where: WhereWent) -> str:
    """Where this month's money went (where_went.py), its figures noted for the tie check."""
    assert deps.today is not None  # answer_by_recipe returns before this without it
    for found in (where.now.found, where.before.found, *where.entries):
        _note(deps, found)
    deps.totals_seen.update(where.stated_differences())
    deps.entries_covered = where.now.found.entry_count + where.before.found.entry_count
    return write_where_went(where, deps.language, deps.today)


def _found_nothing(chosen: Chosen) -> bool:
    second = chosen.second.found.entry_count if chosen.second is not None else 0
    return chosen.counted.found.entry_count + second == 0


def _read_as_line(look: SecondLook, language: str) -> str:
    """ "Dibaca: kopi (kamu tulis: kpoi)."."""
    lines = LINES[language]
    said = [lines.wrote.format(read=read, written=written) for read, written in look.corrected]
    return lines.read_as.format(words=", ".join(said))


def _note_second(deps: AskDeps, chosen: Chosen) -> None:
    """The second total's figures, and for a comparison the differences the answer states:
    code's own arithmetic on two totals it found, noted as figures, as D122's left-over is."""
    assert chosen.second is not None  # the caller checks
    first, other = chosen.counted.found, chosen.second.found
    _note(deps, other)
    if chosen.reading.asking != "compare":
        return  # a share's whole holds the part's entries: they're covered once
    found = differences(chosen.reading, first, other)
    deps.totals_seen.update(abs(difference) for difference in found.values())
    deps.entries_covered = first.entry_count + other.entry_count
