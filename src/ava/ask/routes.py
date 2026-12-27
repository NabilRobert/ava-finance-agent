"""What Ask does with a question the router took (D64): a fixed line, or the holdings rows.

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
from ava.ask.help_answers import AskContext, help_answer
from ava.ask.holdings import OK, HoldingsResult, HoldingsWorth, note_holdings
from ava.ask.prompts import (
    ABOUT_YOSAN_LINES,
    OTHER_ACCOUNT_LINES,
    REFUSAL_LINES,
    ROWS_HEADING,
    SMALL_TALK_LINES,
)
from ava.ask.router import HOLDINGS_ROUTES, HoldingWord, Route, Routed
from ava.ask.tools import AskDeps, look_up_holdings
from ava.metadata.vocabulary import ChatChannel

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
    """The route's fixed line in the question's language; None for any other route."""
    lines = FIXED_LINES.get(routed.route)
    if lines is not None:
        return lines[language]
    return help_answer(routed.route, context, channel, language)


def is_held(holding: HoldingWord, lines: Sequence[Mapping[str, object]]) -> bool:
    """Whether one of the person's own holdings is the one the question names."""
    word = holding.word.casefold()
    for line in lines:
        kind = str(line["kind"]).casefold()
        if holding.kind is not None and kind == holding.kind.value:
            return True
        if kind == word or word in str(line["name"]).casefold().split():
            return True
    return False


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
