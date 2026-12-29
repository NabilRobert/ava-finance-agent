"""Tanya's answer to a question about Yosan's plans (D147): one fixed line, no model.

ask/answer.py asks this once plans apply to the question (ask/plan_gate.py: plans_apply),
before the router's tables and before the model. A message that
parsing/plan_questions.py reads as about the plan, every word of it, gets the line for the
channel it came by (plan_lines.py): one or two plan questions, or the plan named alone
("paket"), which the chats answer with the plan menu. Anything else gets None and goes on
as before. So "nomor rekening
yosan", which the router would turn down as a secret, is told where Yosan's payment details
are, while "nomor rekening saya 1234567890" is no plan question and is still turned down.
Before plans start nothing here runs, and plan questions are routed as they always were.

The line is a fixed answer, so under the plans it costs none of the person's AI questions
(plan_gate.py: only a model's answer counts).
"""

from ava.ask.plan_lines import PLAN_POINTERS, PlanPointer
from ava.metadata.vocabulary import ChatChannel
from ava.parsing.plan_questions import read_plan_message
from ava.parsing.plan_words import PLAN_WORDS


def plan_answer(text: str, language: str, channel: ChatChannel | None) -> str | None:
    """The line pointing to Paket for a plan message; None when `text` isn't one."""
    if read_plan_message(text) is None:
        return None
    word = _plan_word(language)  # first, so an unknown language says what to use
    return pointer_line(PLAN_POINTERS[language], word, channel)


def pointer_line(pointer: PlanPointer, word: str, channel: ChatChannel | None) -> str:
    """The web's page, the chats' word, or both when the channel isn't known."""
    match channel:
        case ChatChannel.WEB:
            return pointer.web
        case ChatChannel.TELEGRAM | ChatChannel.WHATSAPP:
            return pointer.chats.format(word=word)
        case None:
            return pointer.anywhere.format(word=word)


def _plan_word(language: str) -> str:
    """The plan word the chats show people in `language`: the first of its spellings."""
    for word_language, words in PLAN_WORDS.items():
        if word_language == language:
            return words[0]
    raise ValueError(f"{language!r} is not an answer language: use id, en or ja")
