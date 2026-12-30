"""Which rule each code answer is (D157), and what a reader returns when its rule is off.

A rule that is off sends its question to the model, as before code answered it: never to the
next code reader. So a reader checks its rule once it knows the question is its own, before
it looks anything up or notes it, and returns RuleOff; ask/routes.py stops there.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from ava.ask.recipes.reading import Asking
from ava.ask.router import Routed
from ava.metadata.code_rules import CodeRule
from ava.metadata.vocabulary import Route

RECIPE_RULES: Final[Mapping[Asking, CodeRule]] = {
    "total": CodeRule.RECIPE_TOTAL,
    "count": CodeRule.RECIPE_COUNT,
    "biggest": CodeRule.RECIPE_BIGGEST,
    "last": CodeRule.RECIPE_LAST,
    "list": CodeRule.RECIPE_LIST,
    "compare": CodeRule.RECIPE_COMPARE,
    "share": CodeRule.RECIPE_SHARE,
    "average": CodeRule.RECIPE_AVERAGE,
}
# The guard rails' refusals, by the router's route; the kind line's is off_topic's (D156).
REFUSAL_RULES: Final[Mapping[Route, CodeRule]] = {
    Route.SECRETS: CodeRule.SECRETS,
    Route.OTHER_ACCOUNT: CodeRule.OTHER_ACCOUNT,
    Route.ADVICE: CodeRule.ADVICE,
    Route.OFF_TOPIC: CodeRule.OFF_TOPIC,
}


@dataclass(frozen=True)
class RuleOff:
    """A reader's question, whose rule is off: the model answers it."""

    rule: CodeRule


def recipe_rule(asking: Asking, *, is_follow_up: bool, is_second_look: bool) -> CodeRule:
    """A recipe answer's rule: how it was found, else what it asks."""
    if is_second_look:
        return CodeRule.SECOND_LOOK
    if is_follow_up:
        return CodeRule.RECIPE_FOLLOW_UP
    return RECIPE_RULES[asking]


def rule_of(routed: Routed) -> CodeRule | None:
    """The rule to store with a question; None for the model's answer."""
    return routed.rule or REFUSAL_RULES.get(routed.route)
