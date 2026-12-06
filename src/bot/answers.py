"""A question's answer, streamed into one Telegram message as Ava writes it (A5, N7).

Telegram allows about one edit a second per chat, so the message is edited
at most once a second; the last edit shows the whole answer. Citations are
taken out: they are for Ava's grounding check, not for people.
"""

import time

from aiogram.types import Message

from ava_client import AvaClient
from bot import replies
from bot.lines import Lines

EDIT_INTERVAL_SECONDS = 1.0
CHANNEL = "telegram"  # where Ava's Ask thread says these messages came from (D37)


class _Streamed:
    """The answer so far, and when the message was last edited."""

    def __init__(self, message: Message) -> None:
        self.message = message
        self.pieces: list[str] = []
        self.shown = replies.THINKING
        self.last_edit = time.monotonic()

    async def show(self, text: str, force: bool = False) -> None:
        is_due = time.monotonic() - self.last_edit >= EDIT_INTERVAL_SECONDS
        if text and text != self.shown and (force or is_due):
            await self.message.edit_text(text)
            self.shown, self.last_edit = text, time.monotonic()


def _final_text(streamed: _Streamed, event: dict[str, object], lines: Lines) -> str:
    if event.get("type") == "done":
        return replies.without_citations("".join(streamed.pieces))
    refusals = {
        "awaiting_approval": lines.still_waiting,
        "rate_limited": lines.slow_down,
        "unsupported_language": lines.other_language,  # D41: the model never saw it
    }
    return refusals.get(str(event.get("reason")), lines.answer_failed)


async def stream_answer(message: Message, client: AvaClient, user_id: str, question: str) -> None:
    lines = replies.lines_for(message.from_user)
    placeholder = await message.answer(replies.THINKING)
    streamed = _Streamed(placeholder)
    final = lines.answer_failed
    async for event in client.ask(user_id, question, channel=CHANNEL):
        if event.get("type") == "text":
            streamed.pieces.append(str(event["text"]))
            await streamed.show(replies.without_citations("".join(streamed.pieces)))
            continue
        final = _final_text(streamed, event, lines)
    await streamed.show(final, force=True)
