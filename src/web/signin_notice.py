"""The sign-in notice: on every new web sign-in, the bot tells the person (2.2). A password
reset (forgot password, D92) sends the same kind of notice, saying the password changed.

"New sign-in to Yosan on the web: Chrome on Mac, 19/12 14:02. Not you?" with a "Not me"
button that signs out everywhere (bot/signin.py). The browser and system come from the
User-Agent through ua-parser; no address or place is read or kept. A person with no
Telegram yet (a web sign-up that hasn't connected a chat) gets no notice, and a notice
that can't be sent never fails the sign-in.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from fastapi import Request
from ua_parser import parse

from bot.signin import not_me_button
from bot.signin_lines import SigninLines, signin_lines_in
from web.state import web_state

log = logging.getLogger(__name__)


def browser_name(user_agent: str, lines: SigninLines) -> str:
    """ "Chrome on Mac OS X", or the line for a browser ua-parser doesn't know."""
    parsed = parse(user_agent)
    browser = parsed.user_agent.family if parsed.user_agent else None
    system = parsed.os.family if parsed.os else None
    if not browser or browser == "Other":
        return lines.unknown_browser
    if not system or system == "Other":
        return browser
    return lines.browser_on_system.format(browser=browser, system=system)


def local_time(now: datetime, time_zone: str | None, lines: SigninLines) -> str:
    try:
        zone = ZoneInfo(time_zone or "UTC")
    except ZoneInfoNotFoundError:
        zone = ZoneInfo("UTC")
    return now.astimezone(zone).strftime(lines.time_format)


async def send_signin_notice(request: Request, user_id: str) -> None:
    """Tells the person's Telegram that this browser just signed in."""
    await _tell_about_this_browser(request, user_id, lambda lines: lines.notice)


async def send_password_changed_notice(request: Request, user_id: str) -> None:
    """Tells the person's Telegram that this browser reset their password."""
    await _tell_about_this_browser(request, user_id, lambda lines: lines.reset_notice)


async def _tell_about_this_browser(
    request: Request, user_id: str, template_of: Callable[[SigninLines], str]
) -> None:
    state = web_state(request)
    try:
        answer = await state.ava.call("GET", f"/v1/people/{user_id}/reach")
        answer.raise_for_status()
    except httpx.HTTPError as error:
        log.warning("The sign-in notice wasn't sent: %s", type(error).__name__)
        return
    reach = answer.json()
    telegram_user_id = reach.get("telegram_user_id")
    if telegram_user_id is None:
        return
    lines = signin_lines_in(reach.get("language"))
    text = template_of(lines).format(
        browser=browser_name(request.headers.get("user-agent", ""), lines),
        time=local_time(datetime.now(UTC), reach.get("time_zone"), lines),
    )
    await state.tell_with_buttons(int(telegram_user_id), text, not_me_button(lines))
