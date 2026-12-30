"""Which questions needed the AI (D150): every question in one group, for "Yosan at work".

A question's group comes from what Ava stored about it: its route (`request_routes`, since
migration 0070), whether its answer came from the cache, its status, and whether a generate
step ran. Neither the route nor the step is enough alone:
- the agent's and the holdings routes go to a model (the holdings rows agent writes their
  sentence, ask/answer.py), but a cached answer, or one stopped before the model by the
  spending cap or the day's limit, never reaches it;
- fixed lines are recorded as a generate step too, with no model (ask/answer.py:
  _generate_once), so a step on a fixed route proves nothing.

"Used the AI" means a model wrote, or tried to write, the answer. The judge that grades a
sample isn't counted: its cost is already in "Spent today". Small talk is shown but kept
out of the share, which it would flatter, and so is a question with no route (from before
0070, or turned away before the router read it), which is neither.
"""

from collections.abc import Collection, Mapping
from enum import StrEnum
from typing import Final

from ava.metadata.vocabulary import RequestKind, RequestStatus, Route, StepKind


class AiGroup(StrEnum):
    AI = "ai"  # a model wrote or tried to write the answer
    PLAIN = "plain"  # a money or holdings question code answered (D125, D155)
    FIXED = "fixed"  # about Yosan, or a how-to the help page answers (D124)
    SMALL_TALK = "small_talk"  # "halo", "makasih" (D112)
    REFUSED = "refused"  # a fixed refusal, or turned away by a limit before any answer
    CACHE = "cache"  # an answer kept from before
    UNKNOWN = "unknown"  # no route stored


# Where each route's question goes when nothing stops it on the way. A new Route needs a
# group here: tests/ava/activity/test_ai_share.py fails until it has one.
ROUTE_GROUPS: Final[Mapping[Route, AiGroup]] = {
    Route.AGENT: AiGroup.AI,
    Route.HOLDING_VALUE: AiGroup.AI,
    Route.HOLDINGS_LIST: AiGroup.AI,
    Route.OWED_TOTAL: AiGroup.AI,
    Route.NET_WORTH: AiGroup.AI,
    Route.PLAIN_QUESTION: AiGroup.PLAIN,
    Route.PLAIN_HOLDINGS: AiGroup.PLAIN,  # a holdings question code answered (D155)
    Route.RECIPE_QUESTION: AiGroup.PLAIN,  # an entries question code answered by recipe
    Route.RECIPE_SECOND_LOOK: AiGroup.PLAIN,  # the same, after the second look
    Route.SAVING_TIPS: AiGroup.PLAIN,  # saving tips code wrote from the month's totals (D156)
    Route.ABOUT_WHAT: AiGroup.FIXED,
    Route.ABOUT_HOW: AiGroup.FIXED,
    Route.ABOUT_WHO: AiGroup.FIXED,
    Route.HELP_DELETE: AiGroup.FIXED,
    Route.HELP_RECEIPT: AiGroup.FIXED,
    Route.HELP_CURRENCY: AiGroup.FIXED,
    Route.HELP_BUDGET: AiGroup.FIXED,
    Route.PLAN_QUESTION: AiGroup.FIXED,  # a line pointing to Paket, no model (D147)
    Route.COMPLAINT: AiGroup.FIXED,  # a line pointing to a report, no model (D158)
    Route.GREETING: AiGroup.SMALL_TALK,
    Route.THANKS: AiGroup.SMALL_TALK,
    Route.NO_WORDS: AiGroup.SMALL_TALK,
    Route.SECRETS: AiGroup.REFUSED,
    Route.OTHER_ACCOUNT: AiGroup.REFUSED,
    Route.ADVICE: AiGroup.REFUSED,
    Route.OFF_TOPIC: AiGroup.REFUSED,
}
MODEL_ROUTES: Final = frozenset(
    route for route, group in ROUTE_GROUPS.items() if group is AiGroup.AI
)
OUTSIDE_THE_SHARE: Final = frozenset({AiGroup.SMALL_TALK, AiGroup.UNKNOWN})


def group_of(
    route: Route | None, cache_hit: bool | None, status: RequestStatus, has_generate: bool
) -> AiGroup:
    """The group of one question. `route` None: none was stored."""
    if route is None:
        return AiGroup.UNKNOWN
    group = ROUTE_GROUPS[route]
    # A limit turned it away (the day's, the cap, the plan, the line), whatever it would have
    # been: a plain question refused was never answered by code (bug 196). Small talk is
    # never refused so, and stays out of the share.
    if status == RequestStatus.REFUSED and group is not AiGroup.SMALL_TALK:
        return AiGroup.REFUSED
    if group is not AiGroup.AI:
        return group
    if cache_hit:
        return AiGroup.CACHE
    # Still running past the cache and the cap: it is in the model's line.
    if has_generate or status == RequestStatus.RUNNING:
        return AiGroup.AI
    return AiGroup.REFUSED


def question_group(
    kind: RequestKind,
    route: Route | None,
    cache_hit: bool | None,
    status: RequestStatus,
    step_kinds: Collection[StepKind],
) -> AiGroup | None:
    """A listed request's group; None for anything but a question."""
    if kind != RequestKind.ASK:
        return None
    return group_of(route, cache_hit, status, StepKind.GENERATE in step_kinds)
