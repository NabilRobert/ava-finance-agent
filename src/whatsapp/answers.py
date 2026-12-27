"""Ask on WhatsApp (D69): the whole answer in one message, once Yosan has written it.

Telegram shows the answer growing by editing its message; WhatsApp can't edit, so the
service waits for the end of Ava's stream and sends it once, laid out as the bot lays it
out (src/bot/formatting.py) and rewritten in WhatsApp's marks. The question joins the
person's Ask thread with the `whatsapp` channel, as Telegram's does with `telegram` (D37).
Refusals are the bot's own lines (`bot.answers.refusal_line`), so a refusal added for
Telegram reads the same here. While Ava writes, the chat shows "typing…" (typing_sign.py,
D116).

The question carries the message's own idempotency key (IncomingMessage.request_key), so
WAHA's retry of a message, or a second copy of it, gets the first answer back from Ava
without running the model again: Ava then sends only the first answer's `done` event, its
whole text in `answer`, and that is what is sent again. The first answer's ungrounded
warning came as its own text event, which isn't kept, so it is added back from the `done`
event's `is_grounded`, in Ava's own words (bug hunt 115).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from ava.ask.grounding import ungrounded_warning
from ava.ask.quick_questions import QUICK_QUESTIONS, QuickKind
from bot.answers import refusal_line
from bot.formatting import answer_text
from whatsapp.context import CHANNEL, ChatContext, Voice
from whatsapp.formatting import as_whatsapp
from whatsapp.typing_sign import typing_in
from whatsapp.words import Word

# The typed words that ask Telegram's quick questions (D125, ask/quick_questions.py).
QUICK_KINDS: Final[dict[Word, QuickKind]] = {
    Word.THIS_MONTH: "this_month",
    Word.LEFT: "left",
    Word.BY_CATEGORY: "by_category",
}


@dataclass(frozen=True)
class Question:
    text: str
    request_key: str  # the message's key for its question (IncomingMessage.request_key)
    chat_id: str  # where the message came from, and where "typing…" shows


def quick_question(word: Word, voice: Voice) -> str | None:
    """The quick question a typed word asks, in the person's language; None for other words."""
    kind = QUICK_KINDS.get(word)
    return None if kind is None else QUICK_QUESTIONS[kind][voice.language].question


async def answer(context: ChatContext, user_id: str, question: Question, voice: Voice) -> str:
    """The answer, or the refusal, as one message, with "typing…" shown until it's ready."""
    async with typing_in(context.gateway, question.chat_id):
        return await _written(context, user_id, question, voice)


async def _written(context: ChatContext, user_id: str, question: Question, voice: Voice) -> str:
    pieces: list[str] = []
    key = question.request_key
    events = context.client.ask(user_id, question.text, channel=CHANNEL, idempotency_key=key)
    async for event in events:
        kind = event.get("type")
        if kind == "text":
            pieces.append(str(event["text"]))
        elif kind == "done" and not pieces:  # a repeat: only the first answer's done event
            pieces.extend(_repeated(event))
        elif kind != "done":
            return refusal_line(event.get("reason"), voice.bot)
    written = as_whatsapp(answer_text("".join(pieces), voice.bot))
    return written or voice.bot.answer_failed


def _repeated(done: Mapping[str, object]) -> list[str]:
    """A repeat's answer, with the warning its first answer carried when it wasn't grounded."""
    first_answer = str(done.get("answer") or "")
    if done.get("is_grounded") is False and first_answer:
        return [first_answer, ungrounded_warning(first_answer)]
    return [first_answer]
