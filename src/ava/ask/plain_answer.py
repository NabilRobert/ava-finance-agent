"""Answers a plain money question from the entries, with no model (D125).

ask/answer.py calls `answer_plainly` for a question the router sends to the agent. If code
knows every word (plain_reader.py), it runs the entries tool's own search (entries/search.py)
for the period, notes what it found exactly as the tool does (so citations, the entry count
and the answer's grading work as for the agent), writes the sentence (plain_replies.py) and
fills the entries table with real citations. Otherwise it returns None and the agent
answers, as before. No model is called, so it works when the provider is down or the
month's cap is reached.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.answer_tables import fill_table
from ava.ask.code_rules import RuleOff
from ava.ask.plain_reader import Asked, PlainQuestion, read_plain
from ava.ask.plain_replies import Found, write_answer
from ava.ask.tools import AskDeps, note_found
from ava.database.owner_scope import scope_to
from ava.entries.biggest_by_currency import find_biggest_in_each_currency
from ava.entries.custom_categories import custom_names
from ava.entries.search import EntryQuery, EntrySearch, find_entries
from ava.metadata.code_rules import CodeRule
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, OwnerKind, StepKind

EXAMPLE_ROWS = 3  # the biggest entries listed under a total, as its cited examples


async def answer_plainly(deps: AskDeps, text: str, is_follow_up: bool) -> str | RuleOff | None:
    """The answer with its entries table filled in; None when the question isn't plain, and
    RuleOff when it is but its rule is off (D157)."""
    if deps.today is None:
        return None  # set by the gates before this runs; without it no period can be read
    async with deps.engine.connect() as connection:
        await scope_to(connection, deps.owner)
        is_business = deps.owner.kind == OwnerKind.BUSINESS
        spending = await custom_names(connection, deps.owner, EntryDirection.SPENDING)
        income = await custom_names(connection, deps.owner, EntryDirection.INCOME)
        asked = Asked(deps.today, [*spending, *income], is_follow_up, is_business, income)
        question = read_plain(text, asked)
        if question is None:
            return None
        if CodeRule.PLAIN_QUESTION in deps.rules_off:
            return RuleOff(CodeRule.PLAIN_QUESTION)
        with deps.recorder.step(StepKind.FIND_ENTRIES):
            found = await _search(connection, deps.owner, question)
    _note(deps, found)
    written = write_answer(question, _found_of(found), deps.language)
    return fill_table(written, found.rows, deps.today, deps.language)


async def _search(
    connection: AsyncConnection, owner: Owner, question: PlainQuestion
) -> EntrySearch:
    """The period's entries, narrowed to the question's side and category: totals over all
    of them, and the biggest few (or the N asked for) to list."""
    query = EntryQuery(
        question.period.first,
        question.period.last,
        category=question.category,
        direction=question.direction,
        biggest_first=True,
    )
    if question.shape == "biggest":  # each currency's own biggest (bug 212)
        return await find_biggest_in_each_currency(connection, owner, query, question.count)
    return await find_entries(connection, owner, query, limit=_rows_listed(question))


def _rows_listed(question: PlainQuestion) -> int:
    """How many entries the answer lists and cites. "Left" lists none: its two totals are
    the answer, and rows fetched but never cited would read as an answer that should cite.
    Keep it at none: "kurang Rp38.000" carries its minus in words, and the tie check accepts
    that only from an answer that pulled no entries (D122, bug 144)."""
    match question.shape:
        case "biggest":
            return question.count
        case "left":
            return 0
        case _:
            return EXAMPLE_ROWS


def _note(deps: AskDeps, found: EntrySearch) -> None:
    """What was found, kept as the entries tool keeps it: the cited ids, the amounts and
    totals the grounding check accepts, and the entry count shown under the answer."""
    deps.retrieved_entry_ids.update(uuid.UUID(str(row["entry_id"])) for row in found.rows)
    note_found(deps, found)


def _found_of(found: EntrySearch) -> Found:
    """The search as the reply reads it. "Left" takes D122's own left-over figure, which the
    search works out for a question no category narrows; the reply never subtracts."""
    is_in_each_currency = len(found.currencies) > 1
    if found.left_over is None:
        return Found(
            found.totals,
            found.category_totals,
            found.entry_count,
            found.rows,
            is_in_each_currency=is_in_each_currency,
        )
    return Found(
        found.totals,
        found.category_totals,
        found.entry_count,
        found.rows,
        left=found.left_over["left_minor_units"],
        no_income=found.left_over["no_income_noted"],
        is_in_each_currency=is_in_each_currency,
    )
