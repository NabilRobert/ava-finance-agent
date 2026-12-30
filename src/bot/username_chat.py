"""A Yosan username in either chat (D144): what "username", "username citra" and Telegram's
suggestion button get back, in the person's language. Shared by the bot and the WhatsApp
service, which only send the text (and Telegram, a button for `offered`).

Ava normalises, checks and counts the change limit (ava/people/username_service.py); the
chat only puts its answer into words. A frozen account can read its username but not change
it: the caller's own paused line is said instead.
"""

from dataclasses import dataclass

from ava.people.username_service import CHANGE_WINDOW, CHANGES_ALLOWED
from ava.people.usernames import MAX_LENGTH, MIN_LENGTH, typed_username
from ava_client import AvaClient
from ava_client.usernames import (
    UsernameResponse,
    UsernameSavedResponse,
    read_username,
    save_username,
)
from bot.frozen import InChat, read_frozen_response
from bot.language import Language
from bot.plan_lines import written_day
from bot.username_lines import USERNAME_LINES, UsernameLines


@dataclass(frozen=True)
class UsernameAnswer:
    text: str
    offered: str | None = None  # a free name Telegram puts on a button; None for none


@dataclass(frozen=True)
class UsernameChat:
    """Who is asking, and how their chat says things."""

    client: AvaClient
    user_id: str
    language: Language
    chat: InChat  # the frozen line is each chat's own (D102, D160)


async def username_reply(chat: UsernameChat, typed: str) -> UsernameAnswer:
    """The answer to the word: alone it says theirs (or how to choose one), with a name it
    saves that name."""
    if typed == "":
        response = await read_username(chat.client, chat.user_id)
        response.raise_for_status()
        return _current(response.json(), chat.language)
    if len(typed_username(typed)) > MAX_LENGTH:
        return await _too_long(chat)
    return await _saved(chat, typed, only_if_unset=False)


async def _too_long(chat: UsernameChat) -> UsernameAnswer:
    """Longer than a username once trimmed as Ava trims it, so Ava's first check would refuse
    it: the chat says the length rule with a free name and sends nothing to save. Sending
    the text broke on Ava's 200-character limit (a 422, no reply); sending a cut of it could
    end in spaces Ava trims and save the name before them, with the words after it lost
    (bug 187 and its follow-up)."""
    response = await read_username(chat.client, chat.user_id)
    response.raise_for_status()
    suggestion = response.json()["suggestion"]
    return UsernameAnswer(_format_rule(USERNAME_LINES[chat.language], suggestion), suggestion)


async def button_reply(chat: UsernameChat, suggestion: str) -> UsernameAnswer:
    """The suggestion's button: it sets that name only while they have none, so an old
    button never changes one chosen since."""
    return await _saved(chat, suggestion, only_if_unset=True)


async def _saved(chat: UsernameChat, typed: str, *, only_if_unset: bool) -> UsernameAnswer:
    response = await save_username(chat.client, chat.user_id, typed, only_if_unset=only_if_unset)
    frozen = read_frozen_response(response)
    if frozen is not None:
        return UsernameAnswer(frozen.line(chat.chat))
    response.raise_for_status()
    return saved_answer(response.json(), typed_username(typed), chat.language)


def saved_answer(saved: UsernameSavedResponse, typed: str, language: Language) -> UsernameAnswer:
    """`typed` is the name as Ava read it, which "taken" names."""
    lines = USERNAME_LINES[language]
    if saved["outcome"] == "set":
        return UsernameAnswer(lines.set.format(username=saved["username"]))
    if saved["outcome"] in ("same", "already_set"):
        return UsernameAnswer(lines.yours.format(username=saved["username"]))
    if saved["outcome"] == "change_limit":
        return UsernameAnswer(_change_limit(lines, saved["next_change_on"], language))
    suggestion = saved["suggestion"]
    if saved["outcome"] == "taken":
        return UsernameAnswer(lines.taken.format(username=typed, suggestion=suggestion), suggestion)
    if saved["problem"] == "refused":
        return UsernameAnswer(lines.refused.format(suggestion=suggestion), suggestion)
    return UsernameAnswer(_format_rule(lines, suggestion), suggestion)


# `suggestion` is typed as Ava's saved answer has it; Ava always sends one with invalid.
def _format_rule(lines: UsernameLines, suggestion: str | None) -> str:
    return lines.format_rule.format(min=MIN_LENGTH, max=MAX_LENGTH, suggestion=suggestion)


def _current(state: UsernameResponse, language: Language) -> UsernameAnswer:
    """Theirs, or the notice's way to choose one with a suggestion to tap."""
    lines = USERNAME_LINES[language]
    if state["username"] is None:
        suggestion = state["suggestion"]
        return UsernameAnswer(lines.notice.format(suggestion=suggestion), suggestion)
    yours = lines.yours.format(username=state["username"])
    if state["changes_left"] == 0:
        return UsernameAnswer(f"{yours}\n{_change_limit(lines, state['next_change_on'], language)}")
    return UsernameAnswer(yours)


def question_text(suggestion: str, is_reminder: bool, language: Language) -> str:
    """The chats' question: the notice the first time, the reminder a week after."""
    lines = USERNAME_LINES[language]
    return (lines.reminder if is_reminder else lines.notice).format(suggestion=suggestion)


def _change_limit(lines: UsernameLines, next_change_on: str | None, language: Language) -> str:
    return lines.change_limit.format(
        count=CHANGES_ALLOWED, days=CHANGE_WINDOW.days, day=written_day(next_change_on, language)
    )
