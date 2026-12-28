"""The plans' refusals in chat (D129): which line, and the day the questions or photos come
back, written as the person's language writes a day ("1 April 2027", "2027年4月1日"). Shared
by Telegram and WhatsApp, as the rest of the refusal lines are (D69)."""

from collections.abc import Mapping
from datetime import date

import httpx

from ava.ask.plain_periods import Period
from ava.ask.plain_replies import period_text
from ava_client import json_object
from bot.language import Language
from bot.lines import Lines


def back_on_text(refusal: Mapping[str, object], language: Language) -> str | None:
    """The refusal's day of return, written out; None when it names none."""
    back_on = refusal.get("back_on")
    if not isinstance(back_on, str):
        return None
    try:
        day = date.fromisoformat(back_on)
    except ValueError:
        return None
    return period_text(Period(day, day), language)


def refusal_of(response: httpx.Response | None) -> Mapping[str, object]:
    """A refused attach's body ({"reason": …, "back_on": …}); empty for anything else."""
    if response is None or response.is_success:
        return {}
    try:
        return json_object(response.json())
    except (ValueError, TypeError):  # not JSON, or not an object: no refusal to read
        return {}


def photo_refused_line(
    refusal: Mapping[str, object], lines: Lines, language: Language
) -> str | None:
    """The line for a photo the plan refused; None for any other refusal, which keeps the
    line it had."""
    day = back_on_text(refusal, language)
    if refusal.get("reason") != "receipt_limit" or day is None:
        return None
    return lines.photo_limit.format(day=day)
