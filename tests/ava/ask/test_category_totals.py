"""Category questions (bug 128): "how much on food", "biggest category this month". The
entries tool finds a category's every entry and adds up each category in SQL, so an answer
never has to guess a category from entry names (src/ava/entries/search.py, ask/tools.py)."""

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

import pytest
from pydantic import TypeAdapter
from pydantic_ai.messages import ToolReturnPart
from sqlalchemy import select

from ava.content.tables import ledger_entries
from ava.entries.search import (
    MAX_ENTRY_ROWS,
    CategoryTotals,
    EntryQuery,
    EntrySearch,
    find_entries,
)
from ava.metadata.records import Owner
from ava.metadata.tables import grades
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.recipe_people import pin_clock
from ...support.scripted_model import found_entries, scripted_model, services_with

DECEMBER_ENDS = date(2026, 12, 31)
DECEMBER = EntryQuery(date(2026, 12, 1), DECEMBER_ENDS)
DECEMBER_ARGS: dict[str, object] = {"date_from": "2026-12-01", "date_to": "2026-12-31"}
# The walkthrough's month: Tagihan is two big bills, Makan is many small meals and coffees.
LISTRIK = 461_000
INTERNET = 330_000
LUNCHES = (46_000,) * 8 + (52_000,)  # 9 entries, 420,000
COFFEES = (31_000,) * 8  # 8 entries, 248,000
MAKAN_TOTAL = sum(LUNCHES) + sum(COFFEES)  # 668,000
TAGIHAN_TOTAL = LISTRIK + INTERNET  # 791,000
MAKAN_ENTRIES = len(LUNCHES) + len(COFFEES)


@dataclass(frozen=True)
class Filed:
    name: str
    amount: int
    category: str | None


def _the_walkthrough_month() -> list[Filed]:
    filed = [Filed("Listrik", LISTRIK, "Tagihan"), Filed("Internet", INTERNET, "Tagihan")]
    filed += [Filed("Makan siang", amount, "Makan") for amount in LUNCHES]
    filed += [Filed("Kopi susu", amount, "Makan") for amount in COFFEES]
    return filed


async def _seed(databases: Databases, user_id: uuid.UUID, filed: list[Filed]) -> None:
    async with databases.owner.begin() as connection:
        for day, entry in enumerate(filed, start=1):
            await connection.execute(
                ledger_entries.insert().values(
                    entry_id=uuid.uuid4(),
                    user_id=user_id,
                    transaction_name=entry.name,
                    amount_minor=entry.amount,
                    currency="IDR",
                    occurred_on=date(2026, 12, min(day, 28)),
                    direction="spending",
                    category=entry.category,
                )
            )


async def _owner_of_the_walkthrough_month(databases: Databases) -> Owner:
    user_id = await add_person(databases.app)
    await _seed(databases, user_id, _the_walkthrough_month())
    return Owner(kind=OwnerKind.USER, owner_id=user_id)


async def _search(
    databases: Databases, owner: Owner, query: EntryQuery, shown: int = MAX_ENTRY_ROWS
) -> EntrySearch:
    async with databases.owner.connect() as connection:
        return await find_entries(connection, owner, query, limit=shown)


async def test_a_category_filter_finds_every_entry_filed_under_it(databases: Databases) -> None:
    owner = await _owner_of_the_walkthrough_month(databases)
    makan = EntryQuery(DECEMBER.date_from, DECEMBER.date_to, category="makan")

    found = await _search(databases, owner, makan)

    assert {row["transaction_name"] for row in found.rows} == {"Makan siang", "Kopi susu"}
    assert found.totals == {"spending": {"IDR": MAKAN_TOTAL}}
    assert found.entry_count == MAKAN_ENTRIES


async def test_a_month_is_added_up_per_category_biggest_first(databases: Databases) -> None:
    owner = await _owner_of_the_walkthrough_month(databases)

    found = await _search(databases, owner, DECEMBER)

    per_category = found.category_totals["spending"]["IDR"]
    assert per_category == {"Tagihan": TAGIHAN_TOTAL, "Makan": MAKAN_TOTAL}
    assert next(iter(per_category)) == "Tagihan"  # the biggest category is the sum, not a bill


async def test_the_entry_count_is_every_entry_the_totals_cover(databases: Databases) -> None:
    owner = await _owner_of_the_walkthrough_month(databases)
    kopi = EntryQuery(DECEMBER.date_from, DECEMBER.date_to, name_contains="kopi")

    found = await _search(databases, owner, kopi, shown=3)

    assert len(found.rows) == 3  # the answer's examples
    assert found.totals == {"spending": {"IDR": sum(COFFEES)}}
    assert found.entry_count == len(COFFEES)


async def test_an_entry_with_no_category_is_found_and_added_up_as_lainnya(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    await _seed(databases, user_id, [Filed("Parkir", 5_000, None), Filed("Lem", 7_000, "Lainnya")])
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)

    found = await _search(
        databases, owner, EntryQuery(DECEMBER.date_from, DECEMBER.date_to, category="Lainnya")
    )

    assert found.entry_count == 2
    assert found.category_totals == {"spending": {"IDR": {"Lainnya": 12_000}}}


async def test_lainnya_is_ranked_by_its_total_with_the_entries_of_no_category(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    filed = [Filed("Makan", 500_000, "Makan"), Filed("Lem", 300_000, "Lainnya")]
    await _seed(databases, user_id, [*filed, Filed("Parkir", 300_000, None)])
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)

    found = await _search(databases, owner, DECEMBER)

    per_category = found.category_totals["spending"]["IDR"]
    assert list(per_category.items()) == [("Lainnya", 600_000), ("Makan", 500_000)]


@pytest.fixture
def in_december(monkeypatch: pytest.MonkeyPatch) -> None:
    """The person asks on the walkthrough month's last day, so "this month" is that month."""
    pin_clock(monkeypatch, DECEMBER_ENDS)


# pydantic-ai types a tool's result as any JSON-like value, so it is checked here once.
_CATEGORY_TOTALS = TypeAdapter(CategoryTotals)


@dataclass
class Answered:
    text: str  # the answer's stream, as the client got it
    is_from_tools: bool  # the numbers_from_tools grade
    categories_seen: set[object] = field(default_factory=set[object])  # of the rows the model saw
    # "Answered from N of your entries": as the done event said, and as the thread kept it.
    sent_count: object = None
    kept_count: object = None


def _quoting_the_category(
    pick: Callable[[dict[str, int]], str], answered: Answered
) -> Callable[[list[ToolReturnPart]], str]:
    """An answer the way the rules ask: the category's total from the tool, and the citation
    of an entry filed under it."""

    def answer(results: list[ToolReturnPart]) -> str:
        content = results[0].content
        assert isinstance(content, dict)
        totals = _CATEGORY_TOTALS.validate_python(content["category_totals_minor_units"])
        per_category = totals["spending"]["IDR"]
        category = pick(per_category)
        found = found_entries(results)
        answered.categories_seen.update(entry["category"] for entry in found)
        cited = next(entry["entry_id"] for entry in found if entry["category"] == category)
        amount = f"{per_category[category]:,}".replace(",", ".")
        return f"- {category}: Rp{amount} [entry:{cited}]"

    return answer


async def _answer(
    databases: Databases,
    question: str,
    tool_args: dict[str, object],
    pick: Callable[[dict[str, int]], str],
) -> Answered:
    user_id = await add_person(databases.app)
    await _seed(databases, user_id, _the_walkthrough_month())
    answered = Answered(text="", is_from_tools=False)
    model = scripted_model(tool_args, _quoting_the_category(pick, answered))
    async with ava_client(databases.app, services_with(model)) as client:
        body = {"user_id": str(user_id), "question": question, "channel": "web"}
        response = await client.post("/v1/questions", json=body, headers=headers())
        thread = await client.get("/v1/chat", params={"user_id": str(user_id)}, headers=headers())
    async with databases.owner.connect() as connection:
        passed = await connection.scalar(
            select(grades.c.passed).where(grades.c.grader == "numbers_from_tools")
        )
    answered.text = response.text
    answered.is_from_tools = bool(passed)
    events = [json.loads(line) for line in response.text.splitlines()]
    answered.sent_count = next(event for event in events if event["type"] == "done")["entry_count"]
    answered.kept_count = thread.json()["messages"][-1]["entry_count"]
    return answered


@pytest.mark.usefixtures("in_december")
async def test_spending_on_a_category_is_its_whole_total(databases: Databases) -> None:
    makan_args = {**DECEMBER_ARGS, "category": "Makan"}

    answered = await _answer(
        # "Remind me" is a word code doesn't read (D125), so the agent answers.
        databases,
        "Remind me how much I spent on food this month?",
        makan_args,
        lambda _: "Makan",
    )

    assert "Makan: Rp668.000" in answered.text
    assert answered.is_from_tools
    assert answered.categories_seen == {"Makan"}  # the tool searched the category only


@pytest.mark.usefixtures("in_december")
async def test_the_answer_counts_every_entry_its_total_covers(databases: Databases) -> None:
    makan_args = {**DECEMBER_ARGS, "category": "Makan"}

    answered = await _answer(databases, "food this month?", makan_args, lambda _: "Makan")

    # One cited entry, but the total is over all of them: the sources line says so.
    assert answered.sent_count == MAKAN_ENTRIES
    assert answered.kept_count == MAKAN_ENTRIES


@pytest.mark.usefixtures("in_december")
async def test_the_biggest_category_is_given_with_its_whole_total(databases: Databases) -> None:
    answered = await _answer(
        databases, "Biggest category this month?", DECEMBER_ARGS, lambda totals: next(iter(totals))
    )

    assert "Tagihan: Rp791.000" in answered.text
    assert answered.is_from_tools
