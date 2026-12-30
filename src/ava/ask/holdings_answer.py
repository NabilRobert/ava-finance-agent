"""A holdings question answered by code alone (D155): read, looked up, written, no model.

Only a first question (holdings rows can't see earlier turns), in Indonesian or English
(D154), whose every word the holdings reader knows (ask/holdings_reader.py), and only when
holdings_worth has holdings to show: assets off, a business, or a holding the person
doesn't have goes on as today, to the holdings rows or the agent, which say why. The
lookup is the tool's own (ask/tools.py: look_up_holdings), so it reads only the person's
own holdings, and it is noted the same way, for the numbers grader and the citation check.
"""

from typing import Final

from ava.ask.code_rules import RuleOff
from ava.ask.holdings import OK, note_holdings
from ava.ask.holdings_reader import read_holdings
from ava.ask.holdings_replies import write_holdings
from ava.ask.tools import AskDeps, look_up_holdings
from ava.metadata.code_rules import CodeRule

CODE_LANGUAGES: Final = frozenset({"id", "en"})


async def answer_holdings(deps: AskDeps, asked: str, is_follow_up: bool) -> str | RuleOff | None:
    """Code's own holdings answer; None for the router's path, as before D155, and RuleOff
    when it reads the question but its rule is off (D157)."""
    if is_follow_up or deps.language not in CODE_LANGUAGES:
        return None
    reading = read_holdings(asked)
    if reading is None:
        return None
    if CodeRule.HOLDINGS in deps.rules_off:
        return RuleOff(CodeRule.HOLDINGS)
    result = await look_up_holdings(deps, deps.today)
    if result["status"] != OK:
        return None
    answer = write_holdings(reading, result, deps.language)
    if answer is not None:
        note_holdings(deps.holdings, result)
    return answer
