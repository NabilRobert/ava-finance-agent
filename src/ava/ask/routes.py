"""What Ask does with a question the router took (D64): a fixed line, or the holdings rows.

`answer_by_code` gives the answers code writes whole, in order: the kind line (D156) and,
once plans apply, a plan question's line pointing to Paket (D147, plan_answer.py), read
ahead of the route so Yosan's own account number is no secret; a fixed route's line, the
refusals among them; the saving tips where the route says so; then, for the agent's route,
where the money went (where_went.py, bug 216), a plain money answer (D125, plain_answer.py)
and one by recipe while AVA_QUESTION_RECIPES_ON is set (D155, recipes/answer.py); then a
holdings answer for the agent's or a holdings route (D155, holdings_answer.py).

The router (ask/router.py) reads the question; this module answers it. A fixed route gets
its line in the question's language, from where the lines already live: the no-advice
line in advice.py, the how-to answers in help_answers.py (D124), which also follow the
context and channel, the others in ask/prompts.py. A holdings route gets holdings_worth's
result, looked up by code before the model, the same call the tool makes, and noted the
same way, so the citation check, the numbers grader and the judge see what they saw
when the model called the tool.

The closed set: a holding the question names counts only if it is one of the person's
own, by its kind, its own kind's name (D61) or a word of its name. Anything else, or
assets switched off, or a business, sends the question on to the agent.
"""

import json
from collections.abc import Mapping, Sequence

from ava.ask.advice import NO_ADVICE_LINES
from ava.ask.chat_memory import RememberedTurn
from ava.ask.help_answers import AskContext, help_answer
from ava.ask.holdings import OK, HoldingsResult, HoldingsWorth, note_holdings
from ava.ask.holdings_answer import answer_holdings
from ava.ask.holdings_reader import held_lines
from ava.ask.kind_line import kind_text
from ava.ask.plain_answer import answer_plainly
from ava.ask.plan_answer import plan_answer
from ava.ask.prompts import (
    ABOUT_YOSAN_LINES,
    OTHER_ACCOUNT_LINES,
    REFUSAL_LINES,
    ROWS_HEADING,
    SMALL_TALK_LINES,
)
from ava.ask.recipes.answer import answer_by_recipe, answer_where_went
from ava.ask.router import HOLDINGS_ROUTES, HoldingWord, Route, Routed
from ava.ask.saving_tips import answer_saving_tips
from ava.ask.tools import AskDeps, look_up_holdings
from ava.metadata.vocabulary import ChatChannel
from ava.request.channel import current_channel

FIXED_LINES: dict[Route, dict[str, str]] = {
    Route.SECRETS: REFUSAL_LINES,
    Route.OFF_TOPIC: REFUSAL_LINES,
    Route.ADVICE: NO_ADVICE_LINES,
    Route.OTHER_ACCOUNT: OTHER_ACCOUNT_LINES,
    Route.ABOUT_WHAT: ABOUT_YOSAN_LINES["what"],
    Route.ABOUT_HOW: ABOUT_YOSAN_LINES["how"],
    Route.ABOUT_WHO: ABOUT_YOSAN_LINES["who"],
    Route.GREETING: SMALL_TALK_LINES["greeting"],
    Route.THANKS: SMALL_TALK_LINES["thanks"],
    Route.NO_WORDS: SMALL_TALK_LINES["no_words"],
}


def fixed_line(
    routed: Routed, language: str, context: AskContext, channel: ChatChannel | None
) -> str | None:
    """The route's fixed line in the question's language; None for any other route. The kind
    line, under OFF_TOPIC, is its own (D156)."""
    if routed.kind_line is not None:
        return kind_text(routed.kind_line, language)
    lines = FIXED_LINES.get(routed.route)
    if lines is not None:
        return lines[language]
    return help_answer(routed.route, context, channel, language)


async def answer_by_code(
    deps: AskDeps,
    asked: str,
    earlier: Sequence[RememberedTurn],
    routed: Routed,
    plans_apply: bool,
) -> tuple[str | None, Routed]:
    """Code's own answer, if it has one, and the route it took; None for the model's."""
    is_follow_up = bool(earlier)
    channel = current_channel()
    fixed = fixed_line(routed, deps.language, deps.context, channel)
    if plans_apply and routed.kind_line is None:  # the kind line comes first (D156)
        line = plan_answer(asked, deps.language, channel)
        if line is not None:
            return line, Routed(Route.PLAN_QUESTION)
    if fixed is not None:
        return fixed, routed
    if routed.route == Route.SAVING_TIPS and deps.today is not None:  # today: set by the gates
        return await answer_saving_tips(deps, earlier, deps.today), routed
    if routed.route == Route.AGENT:
        by_code = await _entries_by_code(deps, asked, earlier)
        if by_code is not None:
            return by_code
    if routed.route in {Route.AGENT, *HOLDINGS_ROUTES}:
        holdings = await answer_holdings(deps, asked, is_follow_up)
        if holdings is not None:
            return holdings, Routed(Route.PLAIN_HOLDINGS)
    return None, routed


async def _entries_by_code(
    deps: AskDeps, asked: str, earlier: Sequence[RememberedTurn]
) -> tuple[str, Routed] | None:
    """Code's answer about entries: where the money went, before D125, which answers its own
    "where did my money go" by category (bug 216); then D125's plain answer; then a recipe's."""
    where = await answer_where_went(deps, asked, earlier)
    if where is not None:
        return where.text, Routed(Route.RECIPE_QUESTION)
    plain = await answer_plainly(deps, asked, bool(earlier))
    if plain is not None:
        return plain, Routed(Route.PLAIN_QUESTION)
    by_recipe = await answer_by_recipe(deps, asked, earlier)
    if by_recipe is None:
        return None
    route = Route.RECIPE_SECOND_LOOK if by_recipe.is_second_look else Route.RECIPE_QUESTION
    return by_recipe.text, Routed(route)


def is_held(holding: HoldingWord, lines: Sequence[Mapping[str, object]]) -> bool:
    """Whether one of the person's own holdings is the one the question names."""
    return bool(held_lines(holding, lines))


def can_answer_from(routed: Routed, result: HoldingsResult) -> bool:
    """Whether the looked-up holdings answer the routed question on their own."""
    if result["status"] != OK:
        return False  # assets off or a business: the agent says why, as before
    if routed.holding is None:
        return routed.route != Route.HOLDING_VALUE
    return is_held(routed.holding, result["lines"])


async def holdings_rows(deps: AskDeps, routed: Routed) -> HoldingsWorth | None:
    """holdings_worth's result for a holdings route code can answer; None for the agent."""
    if routed.route not in HOLDINGS_ROUTES:
        return None
    result = await look_up_holdings(deps, deps.today)
    if result["status"] != OK or not can_answer_from(routed, result):
        return None
    note_holdings(deps.holdings, result)
    return result


def rows_prompt(question: str, rows: HoldingsWorth) -> str:
    """The question with the rows under it, the one message the rows agent reads."""
    return f"{question}\n\n{ROWS_HEADING}\n{json.dumps(rows, ensure_ascii=False)}"
