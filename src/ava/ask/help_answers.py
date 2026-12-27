"""The fixed help answers (D124): how-to questions answered with no model.

Each says what the help page says (ask/help/personal.md, business.md), shorter, in the
asker's context and for the channel they asked from: the web names its buttons, Telegram
its commands, WhatsApp its typed words. A question from no known channel (an MCP client,
a call without the channel header) gets every way. The sentences live in
help_answers.toml; this module only puts them together. Buttons are quoted as the web app
shows them and words as WhatsApp reads them, which a test checks, so a renamed button
can't leave an answer pointing at nothing.

An answer is its head, then the steps for the channel, then its tail; any may be empty.
"""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, TypedDict

from pydantic import TypeAdapter

from ava.metadata.vocabulary import ChatChannel, Route

AskContext = Literal["personal", "business"]
SENTENCES_FILE = Path(__file__).with_name("help_answers.toml")


class Lines(TypedDict):
    """One sentence in each answer language; a missing language fails at start-up."""

    id: str
    en: str
    ja: str


NO_LINE = Lines(id="", en="", ja="")
_SENTENCES = TypeAdapter(dict[str, Lines]).validate_python(
    tomllib.loads(SENTENCES_FILE.read_text(encoding="utf-8"))
)


def _sentence(name: str) -> Lines:
    return _SENTENCES[name]


def _by_channel(
    web: str, telegram: str, whatsapp: str, anywhere: str
) -> Mapping[ChatChannel | None, Lines]:
    return {
        ChatChannel.WEB: _sentence(web),
        ChatChannel.TELEGRAM: _sentence(telegram),
        ChatChannel.WHATSAPP: _sentence(whatsapp),
        None: _sentence(anywhere),
    }


def _nowhere() -> Mapping[ChatChannel | None, Lines]:
    return {channel: NO_LINE for channel in (*ChatChannel, None)}


@dataclass(frozen=True)
class HelpAnswer:
    head: Lines
    # None: asked from no known channel, so the steps name every way.
    steps: Mapping[ChatChannel | None, Lines] = field(default_factory=_nowhere)
    tail: Lines = field(default_factory=lambda: NO_LINE)


_DELETE_STEPS = _by_channel(
    "delete_steps_web", "delete_steps_telegram", "delete_steps_whatsapp", "delete_steps_anywhere"
)
_RECEIPT_STEPS = _by_channel(
    "receipt_steps_web", "receipt_steps_in_chat", "receipt_steps_in_chat", "receipt_steps_in_chat"
)
_CURRENCY_STEPS = _by_channel(
    "currency_steps_web",
    "currency_steps_telegram",
    "currency_steps_whatsapp",
    "currency_steps_anywhere",
)

HELP_ANSWERS: Mapping[Route, Mapping[AskContext, HelpAnswer]] = {
    Route.HELP_DELETE: {
        "personal": HelpAnswer(NO_LINE, _DELETE_STEPS, _sentence("delete_tail")),
        "business": HelpAnswer(
            _sentence("business_delete_head"), _DELETE_STEPS, _sentence("delete_tail")
        ),
    },
    Route.HELP_RECEIPT: {
        "personal": HelpAnswer(NO_LINE, _RECEIPT_STEPS, _sentence("receipt_tail")),
        # A business's files are attached on the web only, whichever channel asks.
        "business": HelpAnswer(_sentence("business_receipt")),
    },
    Route.HELP_CURRENCY: {
        "personal": HelpAnswer(_sentence("currency_head"), _CURRENCY_STEPS),
        "business": HelpAnswer(_sentence("business_currency")),
    },
    Route.HELP_BUDGET: {
        "personal": HelpAnswer(_sentence("budget")),
        "business": HelpAnswer(_sentence("business_budget")),
    },
}


def _in_language(line: Lines, language: str) -> str:
    match language:
        case "id":
            return line["id"]
        case "en":
            return line["en"]
        case "ja":
            return line["ja"]
        case _:
            raise ValueError(f"{language!r} is not an answer language: use id, en or ja")


def help_answer(
    route: Route, context: AskContext, channel: ChatChannel | None, language: str
) -> str | None:
    """The fixed answer to a how-to route in this context, channel and language; None for
    a route that isn't one."""
    answers = HELP_ANSWERS.get(route)
    if answers is None:
        return None
    answer = answers[context]
    sentences = (answer.head, answer.steps[channel], answer.tail)
    in_language = [_in_language(sentence, language) for sentence in sentences]
    return " ".join(sentence for sentence in in_language if sentence)
