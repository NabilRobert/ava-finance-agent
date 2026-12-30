"""'lapor' on WhatsApp (D98): a report or an idea in three typed steps, as /lapor on Telegram.

1. "lapor" asks which: reply 1 for a problem, 2 for an idea.
2. Then the text, up to 2,000 characters; past it, the text is asked for again.
3. The text is shown back: "ya" sends it, "batal" drops it. A card or account number is
   refused at sending, by the same check entries use.

Each question stays open 10 minutes (whatsapp/chat_state.py). Any other message closes it
and is answered as usual, so an entry typed halfway through isn't lost; so is a photo,
since reports take no screenshots. Only an approved person reaches this (conversation.py
answers the others first), and only while REPORTS_ON is on.
"""

import unicodedata
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from typing import Final

from ava.content.report_tables import MAX_REPORT_CHARS
from ava.reports.vocabulary import REPORTS_PER_DAY
from ava_client.reports import ReportKindName, ReportOutcome, send_report
from bot.report_lines import REPORT_LINES as CHAT_LINES
from bot.report_lines import ReportLines
from bot.support_lines import SUPPORT_LINES, with_support
from whatsapp.chat_state import ReportQuestion, ReportStep
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import IncomingMessage
from whatsapp.report_lines import REPORT_LINES, WhatsAppReportLines
from whatsapp.words import Typed, Word

KIND_BY_NUMBER: Final[dict[str, ReportKindName]] = {"1": "bug", "2": "idea"}


@dataclass(frozen=True)
class ReportTurn:
    """One message that answers an open report question."""

    context: ChatContext
    user_id: str
    question: ReportQuestion
    message: IncomingMessage
    typed: Typed | None  # None: not a typed word
    voice: Voice

    def ask_next(self, question: ReportQuestion) -> None:
        """Keeps the question that the reply asks, timed from now."""
        asked = replace(question, asked_at=self.context.state.clock())
        self.context.state.ask_report(self.user_id, asked)

    def written_text(self) -> str | None:
        """The message as a report's text: None for a typed word, a photo or no text."""
        if self.typed is not None or self.message.has_media or self.message.text is None:
            return None
        return self.message.text.strip()


type Step = Callable[[ReportTurn], Awaitable[list[str] | None]]


def _chat(voice: Voice) -> ReportLines:
    return CHAT_LINES[voice.language]


def _own(voice: Voice) -> WhatsAppReportLines:
    return REPORT_LINES[voice.language]


async def reply_in_report(
    context: ChatContext,
    user_id: str,
    message: IncomingMessage,
    typed: Typed | None,
    voice: Voice,
) -> list[str] | None:
    """The reply while a report is being written; None for any other message, which also
    closes an open report question."""
    if not context.is_reports_on:
        return None
    if typed is not None and typed.word is Word.REPORT:
        return [_ask_kind(context, user_id, voice)]
    question = context.state.take_report_question(user_id)
    if question is None:
        return None
    if typed is not None and typed.word is Word.CANCEL:
        return [_chat(voice).cancelled]
    turn = ReportTurn(context, user_id, question, message, typed, voice)
    return await STEPS[question.step](turn)


def _ask_kind(context: ChatContext, user_id: str, voice: Voice) -> str:
    context.state.ask_report(user_id, ReportQuestion("kind", context.state.clock()))
    chat = _chat(voice)
    pick = _own(voice).pick_kind.format(
        bug=chat.bug_name, idea=chat.idea_name, cancel=voice.word(Word.CANCEL)
    )
    return f"{chat.ask_kind}\n{pick}"


async def _pick_kind(turn: ReportTurn) -> list[str] | None:
    """1 or 2: the next message is the text."""
    # Folded (NFKC), as typed words are: a Japanese keyboard sends full-width digits.
    kind = KIND_BY_NUMBER.get(unicodedata.normalize("NFKC", turn.written_text() or ""))
    if kind is None:
        return None
    turn.ask_next(replace(turn.question, step="text", kind=kind))
    chat = _chat(turn.voice)
    ask = chat.ask_bug if kind == "bug" else chat.ask_idea
    return [ask.format(limit=MAX_REPORT_CHARS)]


async def _take_text(turn: ReportTurn) -> list[str] | None:
    """The text: shown back with how to send it, or asked for again past the limit."""
    text = turn.written_text()
    if text is None:
        return None
    chat = _chat(turn.voice)
    if not text or len(text) > MAX_REPORT_CHARS:
        turn.ask_next(turn.question)
        return [chat.too_long.format(limit=MAX_REPORT_CHARS)]
    turn.ask_next(replace(turn.question, step="confirm", text=text))
    voice = turn.voice
    how = _own(voice).how_to_send.format(yes=voice.word(Word.YES), cancel=voice.word(Word.CANCEL))
    return [f"{chat.confirm.format(text=text)}\n\n{how}"]


async def _send(turn: ReportTurn) -> list[str] | None:
    """ "ya" sends it; any other message is taken as itself."""
    if turn.typed is None or turn.typed.word is not Word.YES:
        return None
    kind, text = turn.question.kind, turn.question.text
    if kind is None or text is None:  # a confirm step always has both
        return [_outcome_line("refused", turn)]
    outcome = await send_report(turn.context.client, turn.user_id, kind, text, "whatsapp")
    return [_outcome_line(outcome, turn)]


def _outcome_line(outcome: ReportOutcome, turn: ReportTurn) -> str:
    voice = turn.voice
    if outcome == "sent":
        line = SUPPORT_LINES[voice.language].report
        return with_support(_chat(voice).sent, line, turn.context.support_email)
    if outcome == "sensitive_number":
        return voice.bot.sensitive
    if outcome == "daily_limit":
        return _chat(voice).daily_limit.format(limit=REPORTS_PER_DAY)
    return _own(voice).gone.format(report=voice.word(Word.REPORT))


STEPS: Final[dict[ReportStep, Step]] = {
    "kind": _pick_kind,
    "text": _take_text,
    "confirm": _send,
}
