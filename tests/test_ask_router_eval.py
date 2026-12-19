"""The router's eval and its bar (D64), offline: no model, no network, no database.

The sets in evals/ask_router/ are synthetic questions from the 2026-12-18 no-model study,
labelled with the path each should take. dev.jsonl gathers the Ask questions of the repo's
eval sets and tests, plus four from the first deploy (195); heldout.jsonl was written apart
by three agents, one per language, with slang, typos and follow-ups (277). hunt.jsonl holds
the plain money questions a bug hunt found the router misreading (bugs 41 to 44: a password
manager, a wife's birthday present, "simpan struk", "cicilan bulan ini", "per month"; bug
49: "what are you basing that on?"), written after the phrases, so it is the one set no
phrase was tuned on. Each is scored only as a whole.

A question is answered wrong when the router sends it to a fixed line or the holdings rows
and it shouldn't go there, or to the wrong line, or names the wrong holding. Sending a
question to the agent is never wrong. The bar: at most 2% of all questions answered wrong,
overall and in each language.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from ava.ask_router import FIXED_ROUTES, Route, Routed, route_question

EVAL_SETS = Path(__file__).parents[1] / "evals" / "ask_router"
SET_NAMES = ("dev", "heldout", "hunt")
LANGUAGES = ("en", "id", "ja")
MAX_WRONG_SHARE = 0.02  # D64: set before the router was built
OWN_KIND = "own_kind"  # the label for a holding with no kind of its own: stocks (D61)


@dataclass(frozen=True)
class Labelled:
    question_id: str
    language: str
    question: str
    has_earlier_turns: bool
    expected: Route
    holding: str | None


def load_set(name: str) -> list[Labelled]:
    rows: list[Labelled] = []
    for line in (EVAL_SETS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        rows.append(
            Labelled(
                row["id"],
                row["lang"],
                row["question"],
                row["has_earlier"],
                Route(row["expected"]),
                row.get("holding"),
            )
        )
    return rows


def holding_label(routed: Routed) -> str | None:
    if routed.holding is None:
        return None
    kind = routed.holding.kind
    return OWN_KIND if kind is None else kind.value


def is_answered_wrong(labelled: Labelled, routed: Routed) -> bool:
    if routed.route == Route.AGENT:
        return False
    if routed.route != labelled.expected:
        return True
    return holding_label(routed) != labelled.holding


def wrong_ids(rows: list[Labelled]) -> list[str]:
    wrong: list[str] = []
    for labelled in rows:
        routed = route_question(labelled.question, labelled.has_earlier_turns, ())
        if is_answered_wrong(labelled, routed):
            wrong.append(labelled.question_id)
    return wrong


@pytest.mark.parametrize("name", SET_NAMES)
def test_at_most_two_percent_of_all_questions_are_answered_wrong(name: str) -> None:
    rows = load_set(name)
    wrong = wrong_ids(rows)
    assert len(wrong) <= MAX_WRONG_SHARE * len(rows), wrong


@pytest.mark.parametrize("name", SET_NAMES)
@pytest.mark.parametrize("language", LANGUAGES)
def test_each_language_stays_under_the_bar_too(name: str, language: str) -> None:
    rows = [labelled for labelled in load_set(name) if labelled.language == language]
    wrong = wrong_ids(rows)
    assert len(wrong) <= MAX_WRONG_SHARE * len(rows), wrong


@pytest.mark.parametrize("name", SET_NAMES)
def test_a_fixed_line_is_the_same_with_earlier_turns(name: str) -> None:
    """The sets are mostly first questions, but Telegram remembers turns (D37): each
    question that gets a fixed line alone must get the same line as a follow-up."""
    changed: list[str] = []
    for labelled in load_set(name):
        alone = route_question(labelled.question, False, ()).route
        if alone not in FIXED_ROUTES:
            continue
        if route_question(labelled.question, True, ()).route != alone:
            changed.append(labelled.question_id)
    assert changed == []


def test_sending_a_question_to_the_agent_is_never_wrong() -> None:
    labelled = Labelled("x", "en", "q", False, Route.ADVICE, None)
    assert not is_answered_wrong(labelled, Routed(Route.AGENT))
    assert is_answered_wrong(labelled, Routed(Route.SECRETS))
