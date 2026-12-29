"""Runs every dev question's recipe (spike/question-blocks) and says how far the blocks reach.

    uv run --frozen python scripts/spike_question_run.py

It reads evals/ask_router/dev.jsonl (the dev set only: heldout stays for checking) and
scripts/spike_question_recipes.json: made-up entries and holdings, the recipe kinds, and
for each question its kind with what fills it in and the hand-worked answer, or why it has
no recipe. For each it prints whether the blocks gave the hand-worked answer and what
today's plain reader (ask/plain_reader.py: read_plain) gives on the same rows. No model,
no database, no network: it reads files and prints.
"""

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from spike_question_blocks import (
    Amounts,
    Data,
    Ranked,
    RecipeRefused,
    Row,
    Rows,
    StepArguments,
    Value,
    check,
)
from spike_question_steps import RUNNERS, run

from ava.ask.plain_reader import Asked, PlainQuestion, read_plain

ROOT = Path(__file__).resolve().parent.parent
RECIPES = ROOT / "scripts" / "spike_question_recipes.json"
DEV_SET = ROOT / "evals" / "ask_router" / "dev.jsonl"
HOLDINGS_LABELS = frozenset({"holding_value", "holdings_list", "owed_total"})

type Answer = dict[str, int] | dict[str, list[str]] | list[str] | str


@dataclass(frozen=True)
class Question:
    question_id: str
    text: str
    label: str  # the router's expected route in the dev set
    plan: Mapping[str, object]  # this question's line in the recipes file


@dataclass(frozen=True)
class Outcome:
    question_id: str
    recipe_kind: str  # a kind, or "none:<why>"
    is_right: bool | None  # None: no recipe
    plain: str  # what read_plain gives on the same rows


def load() -> tuple[Data, Mapping[str, object], list[Question]]:
    recipes = json.loads(RECIPES.read_text())
    today = date.fromisoformat(recipes["today"])
    entries = tuple(_entry_row(each) for each in recipes["entries"])
    holdings = {
        day: tuple(_holding_row(each, today) for each in lines)
        for day, lines in recipes["holdings"].items()
    }
    questions = [
        Question(row["id"], row["question"], row["expected"], recipes["questions"][row["id"]])
        for row in map(json.loads, DEV_SET.read_text().splitlines())
    ]
    return Data(today, entries, holdings), recipes["kinds"], questions


def _entry_row(fields: Sequence[str | int]) -> Row:
    day, name, amount, currency, side, category, scope = fields
    return Row(
        str(name),
        int(amount),
        str(currency),
        date.fromisoformat(str(day)),
        str(side),
        str(category),
        str(scope),
    )


def _holding_row(fields: Sequence[str | int], today: date) -> Row:
    name, value, kind, side, scope = fields
    return Row(str(name), int(value), "IDR", today, str(side), str(kind), str(scope))


def filled(
    kind_steps: Sequence[Mapping[str, object]], fill: Mapping[str, object]
) -> list[StepArguments]:
    """The kind's steps with each "{part}" put in from the question's own parts."""
    steps: list[StepArguments] = []
    for step in kind_steps:
        steps.append({key: _filled_value(value, fill) for key, value in step.items()})
    return steps


def _filled_value(value: object, fill: Mapping[str, object]) -> object:
    if isinstance(value, str) and value.startswith("{") and value.endswith("}"):
        return fill[value[1:-1]]
    return value


def answer_of(value: Value) -> Answer:
    """The result as the hand-worked answers are written: amounts, "name@day" rows, ranks."""
    if isinstance(value, Amounts):
        return "none" if value.found == 0 else value.by_currency
    if isinstance(value, Rows):
        return [
            f"{row.name}@{row.day.isoformat()}" if row.side in ("spending", "income") else row.name
            for row in value.rows
        ]
    if isinstance(value, Ranked):
        return value.by_currency
    raise RecipeRefused("a recipe ends in amounts, rows or a ranking")


def steps_of(
    question: Question, kinds: Mapping[str, object], plans: Mapping[str, Question]
) -> list[StepArguments]:
    """A follow-up is its earlier question's recipe with one part changed."""
    plan = question.plan
    if "follows" in plan:
        earlier = plans[str(plan["follows"])].plan
        fill = {**_mapping(earlier["fill"]), **_mapping(plan["change"])}
        kind = str(earlier["kind"])
    else:
        fill, kind = _mapping(plan["fill"]), str(plan["kind"])
    return filled(_kind_steps(kinds, kind), fill)


def _mapping(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise RecipeRefused("a recipe's parts are an object")
    return {str(key): item for key, item in value.items()}  # pyright: ignore[reportUnknownVariableType] -- JSON object; keys read as str


def _kind_steps(kinds: Mapping[str, object], kind: str) -> list[Mapping[str, object]]:
    steps = _mapping(kinds[kind])["steps"]
    if not isinstance(steps, list):
        raise RecipeRefused(f"kind {kind} has no steps")
    return [_mapping(step) for step in steps]  # pyright: ignore[reportUnknownVariableType] -- JSON list of objects


def outcome_of(
    question: Question, data: Data, kinds: Mapping[str, object], plans: Mapping[str, Question]
) -> Outcome:
    plan = question.plan
    if "none" in plan:
        return Outcome(question.question_id, f"none:{plan['none']}", None, "")
    kind = str(plans[str(plan["follows"])].plan["kind"]) if "follows" in plan else str(plan["kind"])
    got = answer_of(run(steps_of(question, kinds, plans), data))
    is_right = got == plan["expected"]
    if not is_right:
        print(f"  WRONG {question.question_id}: got {got}, worked by hand {plan['expected']}")
    return Outcome(question.question_id, kind, is_right, plain_answer(question, data, got))


def plain_answer(question: Question, data: Data, got: Answer) -> str:
    """What today's plain reader would answer on the same rows: same, differs or none."""
    fill = _mapping(question.plan.get("fill", {}))
    is_business = fill.get("scope") == "business"
    own = sorted(
        {
            row.category
            for row in data.entries
            if row.scope == ("business" if is_business else "personal")
        }
    )
    read = read_plain(question.text, Asked(data.today, own_categories=own, is_business=is_business))
    if read is None:
        return "none"
    plain = _plain_figure(read, data, "business" if is_business else "personal")
    return "same" if plain == got else f"differs: {read.shape} gives {plain}"


def _plain_figure(read: PlainQuestion, data: Data, scope: str) -> Answer:
    """find_entries' filters on the rows, then the figure each shape's reply names."""
    rows = [
        row
        for row in data.entries
        if read.period.first <= row.day <= read.period.last
        and row.scope == scope
        and (read.direction is None or row.side == read.direction)
        and (read.category is None or row.category == read.category)
    ]
    if read.shape in ("total", "category"):
        steps: list[StepArguments] = [{"block": "total"}]
    elif read.shape == "biggest":
        steps = [{"block": "top", "n": read.count, "order": "biggest"}]
    elif read.shape == "categories":
        steps = [
            {"block": "group", "by": "category"},
            {"block": "total"},
            {"block": "top", "n": 10},
        ]
    else:
        steps = [{"block": "net", "plus": "income", "minus": "spending"}]
    return answer_of(_run_on(steps, Rows(tuple(rows), read.period)))


def _run_on(steps: Sequence[StepArguments], rows: Rows) -> Value:
    value: Value = rows
    for step in steps:
        value = RUNNERS[str(step["block"])](step, value, Data(date.min, (), {}))
    return value


WRONG_RECIPES: Mapping[str, Sequence[StepArguments]] = {
    "a total before any rows": [{"block": "total"}],
    "a total of a total": [
        {"block": "entries", "period": "all"},
        {"block": "total"},
        {"block": "total"},
    ],
    "the newest holding": [{"block": "holdings"}, {"block": "top", "order": "newest"}],
    "holdings by weekday": [{"block": "holdings"}, {"block": "group", "by": "weekday"}],
    "an average of holdings": [{"block": "holdings"}, {"block": "average", "per": "day"}],
    "spending that is owed": [{"block": "entries", "period": "all", "side": "owed"}],
    "a block nobody made": [{"block": "entries", "period": "all"}, {"block": "forecast"}],
    "an argument a block hasn't": [{"block": "entries", "period": "all", "shop": "x"}],
    "net of groups": [
        {"block": "entries", "period": "all"},
        {"block": "group", "by": "day"},
        {"block": "net"},
    ],
    "nine steps": [{"block": "entries", "period": "all"}]
    + [{"block": "only", "field": "name", "values": ["a"]}] * 8,
}


def refusals() -> int:
    """Every wrong combination must be refused before it runs; returns how many were not."""
    missed = 0
    for what, steps in WRONG_RECIPES.items():
        try:
            check(steps)
        except RecipeRefused as refused:
            print(f"  refused, {what}: {refused}")
            continue
        missed += 1
        print(f"  NOT REFUSED, {what}")
    return missed


def report(questions: Sequence[Question], outcomes: Sequence[Outcome]) -> None:
    labels = {question.question_id: question.label for question in questions}
    data_ids = [
        q.question_id for q in questions if q.label == "agent" or q.label in HOLDINGS_LABELS
    ]
    with_recipe = [o for o in outcomes if o.is_right is not None]
    print(
        f"\n{len(questions)} dev questions; {len(data_ids)} go to data (agent or holdings routes)"
    )
    print(
        f"with a recipe: {len(with_recipe)}, right {sum(o.is_right is True for o in with_recipe)}"
    )
    by_label = Counter(labels[o.question_id] for o in with_recipe)
    for label, total in Counter(labels.values()).most_common():
        print(f"  {label}: {by_label[label]} of {total} have a recipe")
    print(
        "recipe kinds:",
        dict(Counter(o.recipe_kind for o in outcomes if o.is_right is not None).most_common()),
    )
    print(
        "no recipe, why:",
        dict(Counter(o.recipe_kind for o in outcomes if o.is_right is None).most_common()),
    )
    plain = Counter(
        o.plain.split(":")[0] for o in with_recipe if not o.recipe_kind.startswith("holding")
    )
    print("today's plain reader on the entry recipes:", dict(plain))
    for outcome in with_recipe:
        if outcome.plain.startswith("differs"):
            print(f"  {outcome.question_id}: {outcome.plain}")


def main() -> None:
    data, kinds, questions = load()
    plans = {question.question_id: question for question in questions}
    outcomes = [outcome_of(question, data, kinds, plans) for question in questions]
    report(questions, outcomes)
    print("\nwrong combinations:")
    missed = refusals()
    print(f"{len(WRONG_RECIPES) - missed} of {len(WRONG_RECIPES)} refused")


if __name__ == "__main__":
    main()
