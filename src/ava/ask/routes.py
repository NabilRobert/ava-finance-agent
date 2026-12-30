"""What Ask does with a question the router took (D64): a fixed line, or the holdings rows.

`answer_by_code` gives the answers code writes whole, in order: the kind line (D156); a
complaint's line pointing to a report (D158, complaint_lines.py); once plans apply, a plan
question's line pointing to Paket (D147, plan_answer.py), read ahead of the route so Yosan's
own account number is no secret; a fixed route's line, the refusals among them; the saving
tips where the route says so; then, for the agent's route, where the money went
(where_went.py, bug 216), a plain money answer (D125, plain_answer.py) and one by recipe
while AVA_QUESTION_RECIPES_ON is set (D155, recipes/answer.py); then a holdings answer for
the agent's or a holdings route (D155, holdings_answer.py).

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
from dataclasses import replace
from datetime import date

from ava.ask.advice import NO_ADVICE_LINES
from ava.ask.chat_memory import RememberedTurn
from ava.ask.code_rules import RuleOff
from ava.ask.complaint_lines import complaint_line
from ava.ask.complaints import asks_to_open_the_web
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
from ava.ask.router import HOLDINGS_ROUTES, TO_AGENT, HoldingWord, Route, Routed
from ava.ask.saving_tips import answer_saving_tips
from ava.ask.tools import AskDeps, look_up_holdings
from ava.metadata.code_rules import CodeRule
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
    line, under OFF_TOPIC, is its own (D156), and so is a complaint's (D158)."""
    if routed.kind_line is not None:
        return kind_text(routed.kind_line, language)
    if routed.complaint is not None:
        return complaint_line(routed.complaint, language, channel)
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
    channel = current_channel()
    fixed = fixed_line(routed, deps.language, deps.context, channel)
    # The kind line comes first (D156), then a complaint about Yosan (D158), unless it asks how
    # to reach the web, which the plan's web-access line answers (bug 258).
    is_complaint = routed.complaint is not None and not asks_to_open_the_web(asked)
    if plans_apply and routed.kind_line is None and not is_complaint:
        line = plan_answer(asked, deps.language, channel)
        if line is not None:
            return line, Routed(Route.PLAN_QUESTION)
    if fixed is not None:
        return fixed, routed
    if routed.route == Route.SAVING_TIPS and deps.today is not None:  # today: set by the gates
        return await _saving_tips(deps, earlier, deps.today, routed)
    return await _entries_or_holdings(deps, asked, earlier, routed)


async def _saving_tips(
    deps: AskDeps, earlier: Sequence[RememberedTurn], today: date, routed: Routed
) -> tuple[str | None, Routed]:
    """The saving tips (D156); while their rule is off, the agent's, as before (D157)."""
    if CodeRule.SAVING_TIPS in deps.rules_off:
        return None, TO_AGENT
    return await answer_saving_tips(deps, earlier, today), replace(
        routed, rule=CodeRule.SAVING_TIPS
    )


async def _entries_or_holdings(
    deps: AskDeps, asked: str, earlier: Sequence[RememberedTurn], routed: Routed
) -> tuple[str | None, Routed]:
    """Code's answer about entries, then about holdings. A reader whose rule is off ends
    code's turn: the model answers, never the next reader (D157)."""
    if routed.route == Route.AGENT:
        by_code = await _entries_by_code(deps, asked, earlier)
        if isinstance(by_code, RuleOff):
            return None, routed
        if by_code is not None:
            return by_code
    if routed.route in {Route.AGENT, *HOLDINGS_ROUTES}:
        holdings = await answer_holdings(deps, asked, bool(earlier))
        if isinstance(holdings, RuleOff):
            return None, routed
        if holdings is not None:
            return holdings, Routed(Route.PLAIN_HOLDINGS, rule=CodeRule.HOLDINGS)
    return None, routed


async def _entries_by_code(
    deps: AskDeps, asked: str, earlier: Sequence[RememberedTurn]
) -> tuple[str, Routed] | RuleOff | None:
    """Code's answer about entries: where the money went, before D125, which answers its own
    "where did my money go" by category (bug 216); then D125's plain answer; then a recipe's.
    RuleOff as soon as one reads the question and its rule is off."""
    where = await answer_where_went(deps, asked, earlier)
    if where is None:
        return await _plain_or_recipe(deps, asked, earlier)
    if isinstance(where, RuleOff):
        return where
    return where.text, Routed(Route.RECIPE_QUESTION, rule=where.rule)


async def _plain_or_recipe(
    deps: AskDeps, asked: str, earlier: Sequence[RememberedTurn]
) -> tuple[str, Routed] | RuleOff | None:
    plain = await answer_plainly(deps, asked, bool(earlier))
    if isinstance(plain, RuleOff):
        return plain
    if plain is not None:
        return plain, Routed(Route.PLAIN_QUESTION, rule=CodeRule.PLAIN_QUESTION)
    by_recipe = await answer_by_recipe(deps, asked, earlier)
    if by_recipe is None or isinstance(by_recipe, RuleOff):
        return by_recipe
    route = Route.RECIPE_SECOND_LOOK if by_recipe.is_second_look else Route.RECIPE_QUESTION
    return by_recipe.text, Routed(route, rule=by_recipe.rule)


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
