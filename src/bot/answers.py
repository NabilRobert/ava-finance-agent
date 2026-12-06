"""A question's answer, streamed into one Telegram message as Yosan writes it (A5, N7).

Telegram allows about one edit a second per chat, so the message is edited
at most once a second; the last edit shows the whole answer. Each edit is the
model's markdown rebuilt as Telegram formatting (formatting.py), without the
citations: they are for Yosan's grounding check, not for people.
"""

import time

from aiogram.types import Message
from aiogram.utils.formatting import Text

from ava_client import AvaClient
from bot import replies
from bot.cell import sendable
from bot.formatting import answer_text
from bot.lines import Lines

EDIT_INTERVAL_SECONDS = 1.0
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


def _final_text(streamed: _Streamed, event: dict[str, object], lines: Lines) -> Text:
    if event.get("type") == "done":
        answer = answer_text("".join(streamed.pieces), lines)
        return answer if answer.as_kwargs()["text"] else Text(lines.answer_failed)
    refusals = {
        "awaiting_approval": lines.still_waiting,
        "rate_limited": lines.slow_down,
        "unsupported_language": lines.other_language,  # D41: the model never saw it
    }
    return Text(refusals.get(str(event.get("reason")), lines.answer_failed))


async def stream_answer(message: Message, client: AvaClient, user_id: str, question: str) -> None:
    lines = replies.lines_for(message.from_user)
    placeholder = await message.answer(replies.THINKING)
    streamed = _Streamed(placeholder)
    final = Text(lines.answer_failed)
    async for event in client.ask(user_id, question, channel=CHANNEL):
        if event.get("type") == "text":
            streamed.pieces.append(str(event["text"]))
            partial = answer_text("".join(streamed.pieces), lines, is_finished=False)
            await streamed.show(partial)
            continue
        final = _final_text(streamed, event, lines)
    await streamed.show(final, force=True)
