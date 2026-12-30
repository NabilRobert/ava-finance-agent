"""The kinds of answer code writes, each one rule that can be watched (D157), stored as text
in `request_routes.rule` and `code_rule_switches`.

A rule with too many bad signs switches itself off, and its questions go to the model as
before code answered them (ask/rule_watch.py). The guard rails never switch off: a refusal
that goes wrong is still safer than none, so they only alert. The kind line has no rule of
its own: nothing may show that it was sent (D156), so its message is stored as any off-topic
refusal is, under the guard rail `off_topic`.
"""

from enum import StrEnum
from typing import Final


class CodeRule(StrEnum):
    WHERE_WENT = "where_went"  # "habis ke mana": this month against last, by category
    PLAIN_QUESTION = "plain_question"  # D125: a plain total, count or list
    RECIPE_TOTAL = "recipe_total"  # D155's recipes, by what they ask
    RECIPE_COUNT = "recipe_count"
    RECIPE_BIGGEST = "recipe_biggest"
    RECIPE_LAST = "recipe_last"
    RECIPE_LIST = "recipe_list"
    RECIPE_COMPARE = "recipe_compare"
    RECIPE_SHARE = "recipe_share"
    RECIPE_AVERAGE = "recipe_average"
    RECIPE_FOLLOW_UP = "recipe_follow_up"  # the last turn's recipe with one part changed
    SECOND_LOOK = "second_look"  # a recipe found only after the second look
    HOLDINGS = "holdings"  # D155: a holdings question code answered
    SAVING_TIPS = "saving_tips"  # D156
    COMPLAINT = "complaint"  # D158: a complaint about Yosan, pointed to a report
    SECRETS = "secrets"  # the guard rails, below
    OTHER_ACCOUNT = "other_account"
    ADVICE = "advice"
    OFF_TOPIC = "off_topic"  # the kind line's message too (D156)


GUARD_RAILS: Final = frozenset(
    {CodeRule.SECRETS, CodeRule.OTHER_ACCOUNT, CodeRule.ADVICE, CodeRule.OFF_TOPIC}
)


class SwitchedBy(StrEnum):
    """Who made a rule's last change: the watch, or the operator with `ava rules`."""

    WATCH = "watch"
    OPERATOR = "operator"
