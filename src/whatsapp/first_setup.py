"""The first setup in the WhatsApp chat (D43, as Telegram's bot/setup.py): two numbered
questions right after "setuju" opens a new account, one reply per answer.

1. The language, asked in the agreement's language; the next question is in the one chosen.
2. The home currency (D39). Then a welcome says how to record, edit, ask and get help.

Telegram's last two questions are left out: a WhatsApp-only person gets yesterday's summary
with their first message of the day (W6), so its time and time zone don't apply. Only chat
sign-ups are asked; someone who connected with a code set up on Telegram or the web.

Each answer is saved at once with Telegram's `answers` and `save_setup`, so the questions'
language is the person's from then on, and a restart or a pause loses nothing answered. Ava
marks the setup done at the first save, as Telegram's "Later" does, so the web doesn't ask
again. The setup never holds anyone: "nanti" keeps the defaults for the rest, as "Later"
does; an entry (a photo, or any message with a digit) closes it and is recorded as usual;
other typed words ("bantuan", "hapus data") are answered as usual and leave it open; a
question unanswered for 10 minutes closes (chat_state.py). Only a bare small number off the
list, or a message that's none of these, gets the list again.
"""

import logging
from dataclasses import dataclass
from typing import Final, Literal

import httpx

from bot import replies
from bot.language import LANGUAGES, Language
from bot.lines import Lines
from bot.setup import CURRENCIES, LANGUAGE_NAMES, answers
from whatsapp.chat_state import SetupQuestion
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import IncomingMessage
from whatsapp.setup_lines import SETUP_LINES
from whatsapp.words import Typed, Word

log: Final = logging.getLogger(__name__)

STEP_COUNT: Final = 2  # the language, then the home currency
# As conversation.py's amount choices: a bare number up to 9 is a choice, never an amount, so
# "5" off a list of three gets the list again, while "35000" is an entry.
LARGEST_CHOICE_NUMBER: Final = 9

ReadingKind = Literal["answer", "off_list", "entry", "not_an_answer"]


@dataclass(frozen=True)
class Reading:
    """What a message is while a setup question is open."""

    kind: ReadingKind
    number: int = 0  # the number typed, for an answer or one off the list; 0 otherwise


def start_setup(context: ChatContext, user_id: str, language: Language) -> str:
    """Opens the setup for a new chat account; the first question, to send with "accepted"."""
    question = SetupQuestion(context.state.clock(), language)
    context.state.ask_setup(user_id, question)
    return question_text(question)


async def reply_in_setup(
    context: ChatContext, user_id: str, message: IncomingMessage, typed: Typed | None
) -> list[str] | None:
    """The reply while a setup question is open; None for no setup, an entry (which closes
    it) or a typed word other than "nanti", so the message is answered as usual."""
    question = context.state.setup_of(user_id)
    if question is None:
        return None
    if typed is not None:
        is_later = typed.word is Word.LATER
        return await _skip(context, user_id, question) if is_later else None
    reading = read_message(message, len(_options(question)))
    if reading.kind == "entry":
        context.state.forget_setup(user_id)  # the answers given are saved; the rest default
        return None
    if reading.kind == "answer":
        return await _take_answer(context, user_id, question, reading.number)
    return [_asked_again(question, reading)]


def read_message(message: IncomingMessage, option_count: int) -> Reading:
    """A bare number on the list is an answer; one up to 9 past it is off the list. A photo,
    a larger number or text with a digit is an entry, since every entry carries an amount."""
    if message.has_media:
        return Reading("entry")
    text = (message.text or "").strip().rstrip(".")
    # isdecimal, not isdigit: int("²") fails, while a Japanese keyboard's full-width
    # digits are decimal and read as numbers.
    if text.isdecimal():
        number = int(text)
        if 1 <= number <= option_count:
            return Reading("answer", number)
        return Reading("off_list" if number <= LARGEST_CHOICE_NUMBER else "entry", number)
    if any(character.isdecimal() for character in text):
        return Reading("entry")
    return Reading("not_an_answer")


def question_text(question: SetupQuestion) -> str:
    """The question for the next step, its numbered choices and how to reply."""
    lines = SETUP_LINES[question.language]
    if question.choices:
        heading = lines.currency_question
        bot_lines = replies.LINES[question.language]
        labels = [_currency_label(code, bot_lines) for code in CURRENCIES]
    else:
        heading = lines.language_question
        labels = [LANGUAGE_NAMES[code] for code in LANGUAGES]
    numbered = [f"{number}. {label}" for number, label in enumerate(labels, start=1)]
    hint = lines.reply_hint.format(later=Voice(question.language).word(Word.LATER))
    return "\n".join([heading, *numbered, hint])


def _options(question: SetupQuestion) -> tuple[str, ...]:
    return CURRENCIES if question.choices else LANGUAGES


def _currency_label(code: str, bot_lines: Lines) -> str:
    """The label Telegram's button shows: "Rupiah (Rp)" or "Yen (¥)"."""
    return bot_lines.rupiah_button if code == "IDR" else bot_lines.yen_button


def _asked_again(question: SetupQuestion, reading: Reading) -> str:
    lines = SETUP_LINES[question.language]
    if reading.kind == "off_list":
        problem = lines.off_list.format(number=reading.number)
    else:
        problem = lines.not_an_answer
    return f"{problem}\n\n{question_text(question)}"


async def _take_answer(
    context: ChatContext, user_id: str, question: SetupQuestion, number: int
) -> list[str]:
    """Saves the answer and asks the next question, or closes with the welcome. The state
    moves on before Ava is called, so a second quick message answers the next question."""
    if question.choices:
        language, choice = question.language, CURRENCIES[number - 1]
    else:
        language = choice = LANGUAGES[number - 1]
    asked = SetupQuestion(context.state.clock(), language, (*question.choices, choice))
    is_last = len(asked.choices) == STEP_COUNT
    if is_last:
        context.state.forget_setup(user_id)
    else:
        context.state.ask_setup(user_id, asked)
    if not await _is_saved(context, user_id, asked.choices):
        context.state.forget_setup(user_id)  # nothing kept: defaults, and no question open
        return [_closing(question.language, SETUP_LINES[question.language].skipped)]
    if not is_last:
        return [question_text(asked)]
    return [_closing(language, _done_line(asked))]


def _done_line(finished: SetupQuestion) -> str:
    language_code, currency = finished.choices
    bot_lines = replies.LINES[finished.language]
    return SETUP_LINES[finished.language].done.format(
        language=LANGUAGE_NAMES[language_code], currency=_currency_label(currency, bot_lines)
    )


async def _skip(context: ChatContext, user_id: str, question: SetupQuestion) -> list[str]:
    """ "nanti": as Telegram's "Later", the answers so far are kept and the setup is done."""
    context.state.forget_setup(user_id)
    await _is_saved(context, user_id, question.choices)
    return [_closing(question.language, SETUP_LINES[question.language].skipped)]


async def _is_saved(context: ChatContext, user_id: str, choices: tuple[str, ...]) -> bool:
    """Sends the answers so far to Ava. A refusal or an outage is logged, not raised: the
    webhook would answer 500 and WAHA's retry would be read as the next answer."""
    try:
        await context.client.save_setup(user_id, answers(list(choices)))
    except httpx.HTTPError as error:
        log.warning("whatsapp_setup_not_saved error_type=%s", type(error).__name__)
        return False
    return True


def _closing(language: Language, line: str) -> str:
    """The last reply: what happened, then how to use Yosan, in one message."""
    voice = Voice(language)
    welcome = voice.sign_up.welcome.format(edit=voice.word(Word.EDIT), help=voice.word(Word.HELP))
    return f"{line}\n\n{welcome}"
