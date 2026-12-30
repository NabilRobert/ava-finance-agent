"""What code found for a recipe answer, noted as the entries tool notes it (D155), so the
citation check, the figures grader and the answer's entry count see what code saw; and the
lines that say how a word was read. recipes/answer.py writes the answer.
"""

import uuid

from ava.ask.recipes.compared import differences
from ava.ask.recipes.lines import LINES
from ava.ask.recipes.replies import Chosen
from ava.ask.recipes.second_look import SecondLook
from ava.ask.recipes.where_went import WhereWent, write_where_went
from ava.ask.tools import AskDeps, note_found
from ava.entries.search import EntrySearch


def note_entries(deps: AskDeps, found: EntrySearch) -> None:
    """Kept as the entries tool keeps it, so citations and figures are checked the same."""
    deps.retrieved_entry_ids.update(uuid.UUID(str(row["entry_id"])) for row in found.rows)
    note_found(deps, found)


def where_went_answer(deps: AskDeps, where: WhereWent) -> str:
    """Where this month's money went (where_went.py), its figures noted for the tie check."""
    assert deps.today is not None  # answer_by_recipe returns before this without it
    for found in (where.now.found, where.before.found, *where.entries):
        note_entries(deps, found)
    deps.totals_seen.update(where.stated_differences())
    deps.entries_covered = where.now.found.entry_count + where.before.found.entry_count
    return write_where_went(where, deps.language, deps.today)


def read_as_line(look: SecondLook, language: str) -> str:
    """ "Dibaca: kopi (kamu tulis: kpoi)."."""
    lines = LINES[language]
    said = [lines.wrote.format(read=read, written=written) for read, written in look.corrected]
    return lines.read_as.format(words=", ".join(said))


def note_second(deps: AskDeps, chosen: Chosen) -> None:
    """The second total's figures, and for a comparison the differences the answer states:
    code's own arithmetic on two totals it found, noted as figures, as D122's left-over is."""
    assert chosen.second is not None  # the caller checks
    first, other = chosen.counted.found, chosen.second.found
    note_entries(deps, other)
    if chosen.reading.asking != "compare":
        return  # a share's whole holds the part's entries: they're covered once
    found = differences(chosen.reading, first, other)
    deps.totals_seen.update(abs(difference) for difference in found.values())
    deps.entries_covered = first.entry_count + other.entry_count
