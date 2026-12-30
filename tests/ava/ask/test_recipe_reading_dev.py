"""The recipe reader measured on the router's dev questions (D155): right, wrong, and left to
the AI, scored by what each answer finds on made-up entries against the hand-worked recipe.

The questions are evals/ask_router/dev.jsonl; the hand-worked recipes (from the spike,
spike/question-blocks, with a name's total and no period read as this month, as decided)
are evals/question_recipes/dev.jsonl, and the made-up entries entries.jsonl. Each question
goes the way Ask sends it: the router first (fixed lines and holdings are not the recipes'),
then D125's plain reader, then the recipes. Only dev is looked at here; the trial's bar is
scored by the hunter on sealed sets, so nothing here is tuned to these sentences.
"""

import json
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final, Literal, NotRequired, TypedDict

from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.plain_periods import Period, period_of_month, period_of_word
from ava.ask.plain_reader import Asked, read_plain
from ava.ask.plain_words import PERIOD_WORDS
from ava.ask.recipes.answer import choose
from ava.ask.recipes.blocks import Entries, Only, Recipe, Step, Top, Total
from ava.ask.recipes.checks import checked
from ava.ask.recipes.reading import RecipeAsked, read_recipes
from ava.ask.recipes.run import Counted, run_recipe
from ava.ask.router import route_question
from ava.content.tables import ledger_entries
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, OwnerKind, Route

from ...conftest import REPO_ROOT, Databases
from ...support.ava_client import add_person

TODAY: Final = date(2026, 12, 29)  # the spike's today, which the made-up entries are around
EVALS: Final = REPO_ROOT / "evals"
WRONG_SHARE_BAR: Final = 0.02  # of the answered: the trial's bar
UNRUNNABLE: Final = "unrunnable"  # a hand-worked recipe no block runs yet: any answer is wrong

type Outcome = Literal["right", "wrong", "left", "plain", "not_recipes"]


class Expected(TypedDict):
    """A hand-worked recipe, as evals/question_recipes/dev.jsonl writes it."""

    kind: str
    scope: str
    period: NotRequired[str]  # "month:2026-09", "word:this_month"; none for the last time
    names: NotRequired[list[str]]
    n: NotRequired[int]


EXPECTED: Final = TypeAdapter(Expected | None)


@dataclass(frozen=True)
class Owners:
    personal: Owner
    business: Owner
    business_categories: tuple[str, ...]


def _lines(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


async def _seed(databases: Databases) -> Owners:
    business_id = uuid.uuid4()
    user_id = await add_person(databases.app, business_id)
    categories: set[str] = set()
    async with databases.owner.begin() as connection:
        for row in _lines(EVALS / "question_recipes" / "entries.jsonl"):
            is_business = row["scope"] == "business"
            if is_business:
                categories.add(str(row["category"]))
            await connection.execute(
                ledger_entries.insert().values(
                    entry_id=uuid.uuid4(),
                    user_id=None if is_business else user_id,  # one owner per entry
                    business_id=business_id if is_business else None,
                    transaction_name=row["name"], amount_minor=row["amount_minor"],
                    currency=row["currency"], occurred_on=date.fromisoformat(str(row["day"])),
                    direction=row["direction"], category=row["category"],
                )
            )  # fmt: skip
    personal = Owner(kind=OwnerKind.USER, owner_id=user_id)
    business = Owner(kind=OwnerKind.BUSINESS, owner_id=business_id)
    return Owners(personal, business, tuple(sorted(categories)))


def _period(text: str) -> Period | str | None:
    """ "month:2026-09", "month:9", "word:last_week", "day:2026-12-01"; UNRUNNABLE for any
    other, and None for a month that can't be read."""
    kind, _, value = text.partition(":")
    if kind == "month":
        year, _, month = value.rpartition("-")
        return period_of_month(int(month), int(year) if year else None, TODAY)
    if kind == "day":
        day = date.fromisoformat(value)
        return Period(day, day)
    for word in PERIOD_WORDS:
        if kind == "word" and word == value:
            return period_of_word(word, TODAY)
    return UNRUNNABLE


def _expected_recipe(expected: Expected) -> Recipe | None:
    """The hand-worked recipe; None when no block runs it yet."""
    kind, names = expected["kind"], tuple(expected.get("names", []))
    period = None if kind == "last_time" else _period(expected.get("period", ""))
    tails: dict[str, tuple[Step, ...]] = {
        "total_spent": (Total(),),
        "total_named": (Only("name", names), Total()),
        "total_category": (Only("category", names[:1]), Total()),
        "top_n": (Top(expected.get("n", 1)),),
        "last_time": (Only("name", names), Top(1, "newest")),
    }
    tail = tails.get(kind)
    if tail is None or isinstance(period, str):
        return None
    return (Entries(period, EntryDirection.SPENDING), *tail)


def _same(one: Counted, other: Counted) -> bool:
    ids = [row["entry_id"] for row in one.found.rows]
    other_ids = [row["entry_id"] for row in other.found.rows]
    return one.found.totals == other.found.totals and ids == other_ids


async def _outcome(
    connection: AsyncConnection, owners: Owners, question: dict[str, object],
    expected: Expected | None,
) -> Outcome:  # fmt: skip
    text, has_earlier = str(question["question"]), bool(question["has_earlier"])
    if route_question(text, has_earlier, ()).route != Route.AGENT:
        return "not_recipes"
    is_business = expected is not None and expected.get("scope") == "business"
    owner = owners.business if is_business else owners.personal
    own = owners.business_categories if is_business else ()
    if read_plain(text, Asked(TODAY, own, has_earlier, is_business)) is not None:
        return "plain"
    await scope_to(connection, owner)
    asked = RecipeAsked(TODAY, own, (), is_business, has_earlier)
    chosen = await choose(connection, owner, checked(read_recipes(text, asked)))
    if chosen is None:
        return "left"
    recipe = None if expected is None else _expected_recipe(expected)
    if recipe is None:
        return "wrong"
    return (
        "right" if _same(chosen.counted, await run_recipe(connection, owner, recipe)) else "wrong"
    )


async def test_the_recipe_reader_on_dev_keeps_wrong_answers_under_the_bar(
    databases: Databases,
) -> None:
    owners = await _seed(databases)
    expected_by_id = {
        str(row["id"]): EXPECTED.validate_python(row["expected"])
        for row in _lines(EVALS / "question_recipes" / "dev.jsonl")
    }
    outcomes: Counter[Outcome] = Counter()
    wrong: list[str] = []
    async with databases.app.connect() as connection:
        for question in _lines(EVALS / "ask_router" / "dev.jsonl"):
            expected = expected_by_id[str(question["id"])]
            outcome = await _outcome(connection, owners, question, expected)
            outcomes[outcome] += 1
            if outcome == "wrong":
                wrong.append(f"{question['id']}: {question['question']}")
    answered = outcomes["right"] + outcomes["wrong"]
    print(f"\nrecipes on dev: {dict(outcomes)}; wrong: {wrong}")  # read with pytest -s
    assert answered > 0
    assert outcomes["wrong"] <= WRONG_SHARE_BAR * answered, wrong
