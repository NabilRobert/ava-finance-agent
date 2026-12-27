"""The sign-in notice: on every new web sign-in, the bot tells the person (2.2). A password
reset (forgot password, D92) sends the same kind of notice, saying the password changed, and
so does an email added or changed on Account (bug 138b).

"New sign-in to Yosan on the web: Chrome on Mac, 19/12 14:02. Not you?" with a "Not me"
button that signs out everywhere (bot/signin.py). The browser and system come from the
User-Agent through ua-parser; no address or place is read or kept. Someone whose only chat
is WhatsApp hears from Ava with their next reply (ava/signin/signin_notices.py, D117), and
someone with no chat yet (a web sign-up that hasn't connected one) gets no notice. A notice
that can't be sent never fails the sign-in.
"""

import logging
from datetime import UTC, datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from aiogram.types import InlineKeyboardMarkup
from fastapi import Request
from ua_parser import parse

from ava_client.email import SignedInResponse
from bot.signin import not_me_button, not_me_email_button, not_me_password_button
from bot.signin_lines import SigninLines, signin_lines_in
from web.sessions import start_session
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


async def start_told_session(request: Request, person: SignedInResponse) -> str:
    """A session for the person Ava just signed in, by a chat's link or by email, and the
    bot's notice of it; the CSRF token. Without Telegram there's nobody for the bot to tell."""
    user_id, telegram_user_id = person["user_id"], person["telegram_user_id"]
    csrf_token = start_session(request, user_id, telegram_user_id, person["session_from"])
    if telegram_user_id is not None:
        await send_signin_notice(request, user_id)
    return csrf_token


async def send_signin_notice(request: Request, user_id: str) -> None:
    """Tells the person's Telegram that this browser just signed in."""
    await _tell_about_this_browser(request, user_id, "sign_in")


async def send_password_changed_notice(request: Request, user_id: str) -> None:
    """Tells the person's Telegram that this browser reset or changed their password, with
    the "Not me" that also removes it. WhatsApp-only people hear from Ava with their next
    reply (ava/signin/password_notices.py)."""
    await _tell_about_this_browser(request, user_id, "password")


async def send_email_added_notice(request: Request, user_id: str) -> None:
    """Tells the person's Telegram that this browser added or changed their email, with the
    "Not me" that removes it and its password. WhatsApp-only people hear from Ava with their
    next reply (ava/signin/email_notices.py)."""
    await _tell_about_this_browser(request, user_id, "email")


# Which notice: a new sign-in, a password reset or change, or an email added or changed.
type NoticeKind = Literal["sign_in", "password", "email"]


async def _tell_about_this_browser(request: Request, user_id: str, kind: NoticeKind) -> None:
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
    template, buttons = _notice_and_button(kind, lines)
    text = template.format(
        browser=browser_name(request.headers.get("user-agent", ""), lines),
        time=local_time(datetime.now(UTC), reach.get("time_zone"), lines),
    )
    await state.tell_with_buttons(int(telegram_user_id), text, buttons)


def _notice_and_button(kind: NoticeKind, lines: SigninLines) -> tuple[str, InlineKeyboardMarkup]:
    """The notice's words, and the "Not me" that undoes what it tells of."""
    if kind == "email":
        return lines.email_notice, not_me_email_button(lines)
    if kind == "password":
        return lines.reset_notice, not_me_password_button(lines)
    return lines.notice, not_me_button(lines)
