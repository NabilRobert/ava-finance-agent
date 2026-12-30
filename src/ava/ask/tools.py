"""The tools Ava's model may call while answering, each locked to the asking owner (A5, A9).

The owner, the recorder and what was retrieved live in AskDeps, which the
model never sees or sets: it only chooses filters. Every call is a recorded
step. The same functions are served over MCP for other clients (D11).
"""

import uuid
from dataclasses import dataclass, field
from datetime import date

from pydantic_ai import FunctionToolset, RunContext
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.ask.help_answers import AskContext
from ava.ask.help_pages import help_page
from ava.ask.holdings import HoldingsResult, HoldingsSeen, holdings_for_model, note_holdings
from ava.database.owner_scope import scope_to
from ava.entries.search import (
    EntryQuery,
    EntrySearch,
    entry_ids_from,
    find_entries,
    photos_for,
)
from ava.metadata.code_rules import CodeRule
from ava.metadata.records import Owner
from ava.metadata.vocabulary import ErrorType, Route, StepKind
from ava.request.recording import Recorder, StepFailedError


@dataclass
class AskDeps:
    engine: AsyncEngine
    owner: Owner
    context: AskContext
    recorder: Recorder
    # The person's today, for the instructions (ask/agent.py); set once the gates pass.
    today: date | None = None
    # Whether code answers entries questions by recipe (D155); set from AskServices.
    recipes_on: bool = False
    # The code rules switched off (D157), as this process last read them: their questions go
    # to the model. Empty: every rule is on.
    rules_off: frozenset[CodeRule] = frozenset()
    language: str = "en"  # the question's ("en", "id" or "ja"), named in the instructions
    # The router's reading, kept with a refusal too (bug 196); None until the router has read it.
    route: Route | None = None
    retrieved_entry_ids: set[uuid.UUID] = field(default_factory=set[uuid.UUID])
    # Each pulled entry's amount, and every total the tool gave, left-overs included (which
    # can be below zero): what an answer's figures are checked against (ask/graders.py).
    entry_amounts: dict[uuid.UUID, int] = field(default_factory=dict[uuid.UUID, int])
    totals_seen: set[int] = field(default_factory=set[int])
    # How many entries the biggest search's totals covered: the answer's "Answered from N of
    # your entries" (the cited rows are only examples of them). The biggest, not the sum, as
    # one search often narrows an earlier one and would count its entries twice.
    entries_covered: int = 0
    # The pulled entries themselves, for the AI judge only (src/ava/ask/judge.py); never stored.
    pulled_rows: list[dict[str, object]] = field(default_factory=list[dict[str, object]])
    photo_ids: list[str] = field(default_factory=list[str])
    # What holdings_worth returned: the holdings an answer may cite and its figures (A4).
    holdings: HoldingsSeen = field(default_factory=HoldingsSeen)


ask_toolset = FunctionToolset[AskDeps]()


@ask_toolset.tool
# Each argument is a filter the model fills in: they are the tool schema it sees, so they
# stay flat (one object argument would change the schema over MCP).
async def find_my_entries(  # noqa: PLR0913
    ctx: RunContext[AskDeps],
    date_from: date | None = None,
    date_to: date | None = None,
    name_contains: str | None = None,
    category: str | None = None,
    biggest_first: bool = False,
) -> dict[str, object]:
    """The owner's entries between two dates (inclusive), optionally whose name contains a word, or
    in one category (a name from category_totals_minor_units, such as Makan).

    Returns the newest entries, or the biggest amounts of each currency first when biggest_first
    is set (use it for the biggest or largest entries); the totals per direction (spending,
    income) and currency; the same per category, biggest first; and entry_count, how many
    entries the totals cover; and, when no name or category narrows the search, left_over:
    income less spending per currency, worked out by Yosan, with any currency that has spending
    but no income listed in no_income_noted. For a category question ("biggest category", "how
    much on food"), search the dates without name_contains and quote that category's total from
    category_totals_minor_units: the user's words may name a category in another language (food
    is Makan), and an entry's name may not say its category. If the entries shown hold none of
    that category, search again with category set to cite one. Amounts are whole units of the
    entry's own currency (IDR or JPY). Cite each entry you use as [entry:<entry_id>].
    """
    deps = ctx.deps
    try:
        with deps.recorder.step(StepKind.FIND_ENTRIES):
            async with deps.engine.connect() as connection:
                await scope_to(connection, deps.owner)
                found = await find_entries(
                    connection,
                    deps.owner,
                    EntryQuery(
                        date_from,
                        date_to,
                        name_contains,
                        category=category,
                        biggest_first=biggest_first,
                    ),
                )
            if not found.rows:
                raise StepFailedError(ErrorType.EMPTY_RETRIEVAL)
    except StepFailedError:
        # Recorded as a failed step, but answered: "nothing found" is a fair answer.
        return EntrySearch(rows=[]).as_tool_result()
    deps.retrieved_entry_ids.update(uuid.UUID(str(row["entry_id"])) for row in found.rows)
    note_found(deps, found)
    return found.as_tool_result()


def note_found(deps: AskDeps, found: EntrySearch) -> None:
    """What a search found, kept for the answer: its rows fill the entries table, and the
    amounts and totals are what the grounding check accepts. In-process and over MCP alike
    (mcp_tools.py), so the table is never empty over MCP (bug 26)."""
    deps.pulled_rows.extend(found.rows)
    for row in found.rows:
        deps.entry_amounts[uuid.UUID(str(row["entry_id"]))] = int(str(row["amount_minor"]))
    for per_currency in found.totals.values():
        deps.totals_seen.update(per_currency.values())
    for per_currency in found.category_totals.values():
        for per_category in per_currency.values():
            deps.totals_seen.update(per_category.values())
    if found.left_over is not None:
        # Signed: a left-over below zero may only back a figure written with a minus (D122).
        deps.totals_seen.update(found.left_over["left_minor_units"].values())
    deps.entries_covered = max(deps.entries_covered, found.entry_count)


@ask_toolset.tool
async def holdings_worth(ctx: RunContext[AskDeps], day: date | None = None) -> dict[str, object]:
    """What the user owns and owes (their holdings) and their net worth on a day, today if
    no day is given, worked out by Yosan in their home currency.

    Each line is one holding: its own amount, its value, the price used and its time, and
    marks such as "estimate" or "no price yet", already in the user's language. Quote the
    values, totals and marks as given, word for word; never add them up, convert or
    translate them yourself. Cite each holding you use as [holding:<holding_id>].
    For the holding worth the most, use the line of biggest_owned_holding_id (estimates
    count). A status other than "ok" means there are no holdings to show: "assets_off" (the user
    hasn't switched assets on), "personal_only" (a business has no holdings) or
    "day_out_of_range" (only days from 1900 to 2100 are worked out).
    """
    result = await look_up_holdings(ctx.deps, day or ctx.deps.today)
    note_holdings(ctx.deps.holdings, result)
    # A plain JSON object, so the tool's return schema stays as the model has always seen it.
    return {**result}


async def look_up_holdings(deps: AskDeps, day: date | None) -> HoldingsResult:
    """holdings_worth's result, as a recorded step: for the tool, and for the router's
    holdings questions (ask/routes.py), which code looks up before the model."""
    with deps.recorder.step(StepKind.FIND_HOLDINGS):
        async with deps.engine.connect() as connection:
            await scope_to(connection, deps.owner)
            return await holdings_for_model(connection, deps.owner, day, deps.language)


# The name says "search" from before D124: kept, so the gateway's allow-list (ops/gateway)
# and recorded steps stay as they are. It now takes no topic and searches nothing.
@ask_toolset.tool
async def search_my_help(ctx: RunContext[AskDeps]) -> str:
    """Yosan's whole help page for this context: how Yosan works, and money tips."""
    deps = ctx.deps
    with deps.recorder.step(StepKind.SEARCH_HELP):
        return help_page(deps.context)


@ask_toolset.tool
async def list_photos(ctx: RunContext[AskDeps], entry_ids: list[str]) -> list[dict[str, str]]:
    """Ids of the files attached to these entries. Ava sends the files to the user itself."""
    deps = ctx.deps
    wanted = [
        entry_id for entry_id in entry_ids_from(entry_ids) if entry_id in deps.retrieved_entry_ids
    ]
    with deps.recorder.step(StepKind.LIST_PHOTOS):
        async with deps.engine.connect() as connection:
            await scope_to(connection, deps.owner)
            photos = await photos_for(connection, deps.owner, wanted)
    deps.photo_ids.extend(str(photo["attachment_id"]) for photo in photos)
    return [
        {"attachment_id": str(photo["attachment_id"]), "entry_id": str(photo["entry_id"])}
        for photo in photos
    ]
