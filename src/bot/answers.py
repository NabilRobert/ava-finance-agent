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
from bot.formatting import answer_text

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
            await self.message.edit_text(**content.as_kwargs())
            self.shown, self.last_edit = shown, time.monotonic()


def _final_text(streamed: _Streamed, event: dict[str, object]) -> Text:
    if event.get("type") == "done":
        answer = answer_text("".join(streamed.pieces))
        return answer if answer.as_kwargs()["text"] else Text(replies.ANSWER_FAILED)
    if event.get("reason") == "awaiting_approval":
        return Text(replies.STILL_WAITING)
    if event.get("reason") == "rate_limited":
        return Text(replies.SLOW_DOWN)
    return Text(replies.ANSWER_FAILED)


async def stream_answer(message: Message, client: AvaClient, user_id: str, question: str) -> None:
    placeholder = await message.answer(replies.THINKING)
    streamed = _Streamed(placeholder)
    final = Text(replies.ANSWER_FAILED)
    async for event in client.ask(user_id, question, channel=CHANNEL):
        if event.get("type") == "text":
            streamed.pieces.append(str(event["text"]))
            await streamed.show(answer_text("".join(streamed.pieces), is_finished=False))
            continue
        final = _final_text(streamed, event)
    await streamed.show(final, force=True)
