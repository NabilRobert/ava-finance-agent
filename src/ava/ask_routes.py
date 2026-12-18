"""What Ask does with a question the router took (D64): a fixed line.

The router (ask_router.py) reads the question; this module answers it. A fixed route gets
its line in the question's language, from where the lines already live: the no-advice
line in advice.py, the others in ask_prompts.py.
"""

from ava.advice import NO_ADVICE_LINES
from ava.ask_prompts import ABOUT_YOSAN_LINES, OTHER_ACCOUNT_LINES, REFUSAL_LINES
from ava.ask_router import Route, Routed

FIXED_LINES: dict[Route, dict[str, str]] = {
    Route.SECRETS: REFUSAL_LINES,
    Route.OFF_TOPIC: REFUSAL_LINES,
    Route.ADVICE: NO_ADVICE_LINES,
    Route.OTHER_ACCOUNT: OTHER_ACCOUNT_LINES,
    Route.ABOUT_WHAT: ABOUT_YOSAN_LINES["what"],
    Route.ABOUT_HOW: ABOUT_YOSAN_LINES["how"],
    Route.ABOUT_WHO: ABOUT_YOSAN_LINES["who"],
}


def fixed_line(routed: Routed, language: str) -> str | None:
    """The route's fixed line in the question's language; None for any other route."""
    lines = FIXED_LINES.get(routed.route)
    return None if lines is None else lines[language]
