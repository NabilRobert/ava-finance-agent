"""A question's answer, streamed into one Telegram message as Yosan writes it (A5, N7).

Telegram allows about one edit a second per chat, so the message is edited
at most once a second; the last edit shows the whole answer. Each edit is the
model's markdown rebuilt as Telegram formatting (formatting.py), without the
citations: they are for Yosan's grounding check, not for people. A finished answer gets
👍 and 👎 under it (A7); a tap keeps the thumb in Yosan and marks the one chosen. Below
them sit the quick questions (D125): a tap asks one, answered in a new message.
"""

import time
import uuid
from collections.abc import Mapping
from typing import Literal

from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    User,
)
from aiogram.utils.formatting import Text

from ava.ask.kind_line import kind_line_for, kind_line_text
from ava.ask.quick_questions import QUICK_QUESTIONS
from ava_client import AvaClient
from bot import replies
from bot.approval import Tapped
from bot.button_data import QuickAsk, RateAnswer
from bot.cell import sendable
from bot.formatting import answer_text
from bot.frozen import InChat, alert, on_telegram, read_frozen, read_frozen_response
from bot.language import Language, language_of
from bot.limit_lines import back_on_text
from bot.lines import Lines
from bot.people import BotContext

EDIT_INTERVAL_SECONDS = 1.0
Thumb = Literal["up", "down"]
THUMBS: dict[Thumb, str] = {"up": "👍", "down": "👎"}
CHOSEN_MARK = "✓ "  # before the thumb a person picked
HTTP_OK = 200
HTTP_NOT_FOUND = 404  # Ava has no answered question of theirs with that id
CHANNEL = "telegram"  # where Yosan's Ask thread says these messages came from (D37)


class _Streamed:
    """The answer so far, and when the message was last edited."""

    def __init__(self, message: Message) -> None:
        self.message = message
        self.pieces: list[str] = []
        self.shown: str = replies.THINKING
        self.last_edit = time.monotonic()

    async def show(self, content: Text, force: bool = False) -> None:
        # Compared as HTML, so a change of formatting alone still counts as a change.
        shown: str = content.as_html()
        is_due = time.monotonic() - self.last_edit >= EDIT_INTERVAL_SECONDS
        if content.as_kwargs()["text"] and shown != self.shown and (force or is_due):
            await self.message.edit_text(**sendable(content))
            self.shown, self.last_edit = shown, time.monotonic()

    async def finish(self, content: Text, buttons: InlineKeyboardMarkup | None) -> None:
        """The last edit, always sent when there are buttons to add, even if the text is
        already all there."""
        if buttons is None:
            await self.show(content, force=True)
            return
        await self.message.edit_text(**sendable(content), reply_markup=buttons)


def answer_buttons(
    request_id: uuid.UUID, language: Language, chosen: Thumb | None = None
) -> InlineKeyboardMarkup:
    """👍 and 👎 for an answer, the one chosen (if any) with a tick, then the quick questions."""
    thumbs = [
        InlineKeyboardButton(
            text=(CHOSEN_MARK if rating == chosen else "") + thumb,
            callback_data=RateAnswer(request_id=request_id, rating=rating).pack(),
        )
        for rating, thumb in THUMBS.items()
    ]
    quick = [
        InlineKeyboardButton(
            text=per_language[language].label, callback_data=QuickAsk(kind=kind).pack()
        )
        for kind, per_language in QUICK_QUESTIONS.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=[thumbs, quick])


def refusal_line(refusal: Mapping[str, object], lines: Lines, chat: InChat) -> str:
    """What the chat says when Ava refuses a question; WhatsApp says the same (D69)."""
    reason = refusal.get("reason")
    frozen = read_frozen(refusal)
    if frozen is not None:
        return frozen.line(chat)
    back_on = back_on_text(refusal, chat.language)
    if reason == "question_limit" and back_on is not None:
        return lines.question_limit.format(day=back_on)
    refusals = {
        "awaiting_approval": lines.still_waiting,
        "rate_limited": lines.slow_down,
        "unsupported_language": lines.other_language,  # D41: the model never saw it
        "budget_exhausted": lines.questions_tomorrow,  # today's slice is used (D65)
        "daily_limit": lines.questions_tomorrow,  # the person's 30 for today (D66)
        "provider_limit": lines.provider_resting,  # the provider's spend limit (D115)
    }
    return refusals.get(str(reason), lines.answer_failed)


def _final_text(streamed: _Streamed, event: dict[str, object], lines: Lines, chat: InChat) -> Text:
    if event.get("type") == "done":
        answer = answer_text("".join(streamed.pieces), lines)
        return answer if answer.as_kwargs()["text"] else Text(lines.answer_failed)
    return Text(refusal_line(event, lines, chat))


async def stream_answer(
    message: Message,
    client: AvaClient,
    user_id: str,
    question: str,
    asker: User | None = None,  # None: the message's sender, who typed the question
) -> None:
    """The answer in a new message under `message`, in the asker's language; a tapped
    button's message is the bot's own, so its tap names the person who tapped."""
    who = asker or message.from_user
    lines = replies.lines_for(who)
    placeholder = await message.answer(replies.THINKING)
    streamed = _Streamed(placeholder)
    final = Text(lines.answer_failed)
    buttons: InlineKeyboardMarkup | None = None
    # The kind line: plain lines, never boxed, with no thumbs or quick questions (D156).
    is_kind_line = kind_line_for(question) is not None
    async for event in client.ask(user_id, question, channel=CHANNEL):
        if event.get("type") == "text":
            streamed.pieces.append(str(event["text"]))
            partial = answer_text("".join(streamed.pieces), lines, is_finished=False)
            await streamed.show(partial)
            continue
        final = _final_text(streamed, event, lines, on_telegram(who))
        if event.get("is_kind_text") is True:  # the kind text, once, unrated (bug 251)
            is_kind_line = True
            streamed.pieces = [str(event["answer"])]
        if event.get("type") == "done" and event.get("request_id") and not is_kind_line:
            request_id = uuid.UUID(str(event["request_id"]))
            buttons = answer_buttons(request_id, language_of(who))
    if is_kind_line and streamed.pieces:
        final = Text("".join(streamed.pieces))
    await streamed.finish(final, buttons)


async def on_rate(
    callback: CallbackQuery, context: BotContext, callback_data: RateAnswer, tapped: Tapped
) -> None:
    """Keeps the thumb in Yosan, then ticks it under the answer."""
    lines = replies.lines_for(callback.from_user)
    path = f"/v1/questions/{callback_data.request_id}/feedback"
    body = {"user_id": tapped.user_id, "rating": callback_data.rating}
    response = await context.client.call("POST", path, body=body)
    frozen = read_frozen_response(response)
    if frozen is not None:  # an alert: too long to read in a passing toast
        await alert(callback, tapped.shown, frozen.line(on_telegram(callback.from_user)))
        return
    if response.status_code == HTTP_NOT_FOUND:  # gone, or not theirs: no use trying again
        await callback.answer(lines.rating_gone)
        return
    if response.status_code != HTTP_OK:
        await callback.answer(lines.rating_failed)
        return
    language = language_of(callback.from_user)
    chosen = answer_buttons(callback_data.request_id, language, callback_data.rating)
    await tapped.shown.edit_reply_markup(reply_markup=chosen)
    await callback.answer(lines.answer_rated)


async def on_quick(
    callback: CallbackQuery, context: BotContext, callback_data: QuickAsk, tapped: Tapped
) -> None:
    """Asks the quick question tapped, in the person's language, as if they typed it."""
    await callback.answer()
    question = QUICK_QUESTIONS[callback_data.kind][language_of(callback.from_user)].question
    await stream_answer(tapped.shown, context.client, tapped.user_id, question, callback.from_user)


async def send_kind_line(message: Message, text: str) -> None:
    """The kind line above an entry's draft, when its words call for one (D156): a message
    that is an entry never reaches Ask, and nothing is recorded of it."""
    line = kind_line_text(text, language_of(message.from_user))
    if line is not None:
        await message.answer(line)
