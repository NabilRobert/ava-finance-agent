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
event's `is_grounded`, in Ava's own words (bug hunt 115), and in the question's language
that the event names (D122); a repeat of an answer from before then has none, and takes its
question's language as Ava would.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from ava.ask.grounding import ungrounded_warning
from ava.ask.kind_line import kind_line_for
from ava.ask.quick_questions import QUICK_QUESTIONS
from ava.ask.router import is_small_talk
from ava.languages import MESSAGE_LANGUAGE_CODES, detected_language
from ava.parsing.typed_words import QuickKind
from bot.answers import refusal_line
from bot.formatting import answer_text
from whatsapp.context import CHANNEL, ChatContext, Voice
from whatsapp.formatting import as_whatsapp
from whatsapp.rating_line import is_worth_rating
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
    # Ava answers it as a complaint about Yosan (D158), so its line is never rated.
    is_complaint: bool = False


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
    is_rateable = False
    kind_text: str | None = None  # None: the answer is no whole kind text
    key = question.request_key
    events = context.client.ask(user_id, question.text, channel=CHANNEL, idempotency_key=key)
    async for event in events:
        kind = event.get("type")
        if kind == "text":
            pieces.append(str(event["text"]))
        elif kind == "done" and event.get("is_kind_text") is True:
            kind_text = str(event["answer"])  # once, as plain lines, never rated (bug 251)
        elif kind == "done":
            is_repeat = not pieces  # only the first answer's done event
            if is_repeat:
                pieces.extend(repeated_answer(event, question.text, voice))
            _keep_for_rating(context, question, event)
            is_rateable = not question.is_complaint and is_worth_rating(
                question.text, event, is_repeat
            )  # no "was this helpful?" under a complaint's apology (D158)
        else:
            return refusal_line(event, voice.bot, voice.language)
    if kind_text is not None:
        return kind_text
    whole = "".join(pieces)
    # The kind line goes as plain lines, never boxed (D156).
    is_kind_line = kind_line_for(question.text) is not None
    written = whole if is_kind_line else as_whatsapp(answer_text(whole, voice.bot))
    if not written:
        return voice.bot.answer_failed
    if is_rateable:  # never the kind line, a refusal by its route (D156)
        context.state.invitations.open(question.chat_id)
    return written


def _keep_for_rating(context: ChatContext, question: Question, done: Mapping[str, object]) -> None:
    """What the chat's next 👍 or 👎 rates. Not the fixed reply to "makasih" or to a stray
    👍, which answers nothing, nor a complaint's line: a 👎 there is about
    Yosan, not the line (D158)."""
    if question.is_complaint:
        return
    if not is_small_talk(question.text) and kind_line_for(question.text) is None:
        context.state.answers.keep(question.chat_id, str(done["request_id"]))


def repeated_answer(done: Mapping[str, object], question: str, voice: Voice) -> list[str]:
    """A repeat's answer, with the warning its first answer carried when it wasn't grounded."""
    first_answer = str(done.get("answer") or "")
    if done.get("is_grounded") is False and first_answer:
        return [first_answer, ungrounded_warning(_question_language(done, question, voice))]
    return [first_answer]


def _question_language(done: Mapping[str, object], question: str, voice: Voice) -> str:
    """The language the event names; for an older event, the question's, or else the
    person's own, as Ava chooses it (request/owners.py: question_language)."""
    named = done.get("language")
    if isinstance(named, str) and named in MESSAGE_LANGUAGE_CODES:
        return named
    return detected_language(question) or voice.language
