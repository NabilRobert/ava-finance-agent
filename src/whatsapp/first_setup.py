"""The first setup in the WhatsApp chat (D43, as Telegram's bot/setup.py): three numbered
questions right after "setuju" opens a new account, one reply per answer.

1. The language, asked in the agreement's language; the next questions are in the one chosen.
2. The home currency (D39).
3. The time zone, for entry dates and "yesterday", with the currency's zone pre-picked
   (Rupiah: WIB, Yen: JST). Then a welcome says how to record, edit, ask and get help.

Telegram's summary-time question is left out: a WhatsApp-only person gets yesterday's summary
with their first message of the day (W6). Only chat sign-ups are asked; someone who connected
with a code set up on Telegram or the web.

Each answer is saved at once with Telegram's `answers` and `save_setup`, so the questions'
language is the person's from then on, and a restart or a pause loses nothing answered. The
currency's answer saves its zone with it, so a skip, a closed question or a restart before
the zone question never leaves a Yen person on Jakarta time; "nanti" before the currency
keeps Ava's defaults, Rupiah and WIB, which agree. Ava
marks the setup done at the first save, as Telegram's "Later" does, so the web doesn't ask
again. The setup never holds anyone: "nanti" (or "batal", bug 133) keeps the defaults for
the rest, as "Later" does; a choice is its number or its label, typed back with or without
the number ("2. Bahasa Indonesia", "rupiah"); an entry (a photo, or any other message with
a digit) closes it and is recorded as usual; other typed words ("bantuan", "hapus data") are
answered as usual and leave it open; a question unanswered for 10 minutes closes
(chat_state.py). Only a bare small number off the list, or a message that's none of these,
gets the list again.
"""

import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final, Literal

import httpx

from ava.parsing.amount import Currency
from bot import replies
from bot.language import LANGUAGES, Language
from bot.lines import Lines
from bot.setup import CURRENCIES, LANGUAGE_NAMES, TIME_ZONE_CODES, answers
from whatsapp.chat_state import SetupQuestion
from whatsapp.choice_numbers import read_choice_number
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import IncomingMessage
from whatsapp.setup_lines import SETUP_LINES
from whatsapp.words import LARGEST_CHOICE_NUMBER, Typed, Word
from whatsapp.zone_names import zone_position

log: Final = logging.getLogger(__name__)

STEP_COUNT: Final = 3  # the language, the home currency, then the time zone
# The zone a home currency points to: pre-picked in the zone question, and kept when it's
# skipped. Ava's codes (bot/setup.py TIME_ZONE_CODES).
CURRENCY_ZONES: Final[dict[Currency, str]] = {Currency.IDR: "WIB", Currency.JPY: "JST"}
# A line of the list typed back: its number, a dot, bracket or colon, then the label.
LIST_LINE: Final = re.compile(r"(\d+)[.):]? (.+)")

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


def is_setting_up(context: ChatContext, user_id: str) -> bool:
    """Whether this person's first setup has a question open (not a settings change)."""
    question = context.state.setup_of(user_id)
    return question is not None and not question.current


async def reply_in_setup(
    context: ChatContext, user_id: str, message: IncomingMessage, typed: Typed | None
) -> list[str] | None:
    """The reply while a setup question is open; None for no setup, an entry (which closes
    it) or a typed word other than a way out, so the message is answered as usual. The ways
    out are "nanti", the settings' "lewati" and "batal", which answered "no draft waiting"
    and left the question open (bug 133)."""
    question = context.state.setup_of(user_id)
    if question is None or question.current:  # a settings change answers itself (D113)
        return None
    if typed is not None:
        is_later = typed.word in (Word.LATER, Word.SKIP, Word.CANCEL)
        return await _skip(context, user_id, question) if is_later else None
    reading = read_message(message, labels_of(question), zone_codes_of(question))
    if reading.kind == "entry":
        context.state.forget_setup(user_id)  # the answers given are saved; the rest default
        return None
    if reading.kind == "answer":
        return await _take_answer(context, user_id, question, reading.number)
    return [_asked_again(question, reading)]


def read_message(
    message: IncomingMessage, labels: tuple[str, ...], zone_codes: tuple[str, ...] = ()
) -> Reading:
    """A bare number on the list, or a label typed back with or without its number, is an
    answer; a number up to 9 past the list is off it. At the time zone question
    (`zone_codes` are its choices; empty at the others) an offset or a Latin city name is
    one too. A photo, a larger number or other text with a digit is an entry, since every
    entry carries an amount."""
    if message.has_media:
        return Reading("entry")
    text = " ".join((message.text or "").split()).rstrip(".")
    number = read_choice_number(text)
    if number is not None:
        return _numbered(number, len(labels))
    labelled = _read_label(text, labels) or _read_zone(text, zone_codes)
    if labelled is not None:
        return labelled
    if any(character.isdecimal() for character in text):
        return Reading("entry")
    return Reading("not_an_answer")


def _numbered(number: int, option_count: int) -> Reading:
    if 1 <= number <= option_count:
        return Reading("answer", number)
    return Reading("off_list" if number <= LARGEST_CHOICE_NUMBER else "entry", number)


def _read_label(text: str, labels: tuple[str, ...]) -> Reading | None:
    """A list line typed back ("2. Bahasa Indonesia") or a bare label ("Rupiah"); None when
    no label is named. A label under another one's number is asked again, not guessed."""
    line = LIST_LINE.fullmatch(text)
    typed_number, label = (line[1], line[2]) if line is not None else (None, text)
    position = _label_position(label, labels)
    if position is None:
        return None
    if typed_number is not None and read_choice_number(typed_number) != position:
        return Reading("not_an_answer")
    return Reading("answer", position)


def _read_zone(text: str, zone_codes: tuple[str, ...]) -> Reading | None:
    """A zone named by its offset or Latin city (zone_names.py); None when it names none."""
    position = zone_position(text, zone_codes, datetime.now(UTC))
    if position is None:
        return None
    if position in ("shared", "unlisted"):
        # "UTC+9" is WIT and JST, "GMT-5" none of them: asked again, never read as an entry.
        return Reading("not_an_answer")
    return Reading("answer", position)


def zone_codes_of(question: SetupQuestion) -> tuple[str, ...]:
    """The time zone question's choices; empty at the questions before it."""
    return TIME_ZONE_CODES if len(question.choices) == STEP_COUNT - 1 else ()


def _label_position(typed: str, labels: tuple[str, ...]) -> int | None:
    """The place on the list of the label `typed` names: in full, the part before its
    bracket or the part in it ("Rupiah" or "Rp" for "Rupiah (Rp)", "WIB" or "Jakarta" for
    "WIB (Jakarta)"), case and width aside; None for no label."""
    wanted = _folded(typed)
    for position, label in enumerate(labels, start=1):
        short, _, bracketed = label.partition(" (")
        names = {_folded(label), _folded(short), _folded(bracketed.rstrip(")"))} - {""}
        if wanted in names:
            return position
    return None


def _folded(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def question_text(question: SetupQuestion) -> str:
    """The question for the next step, its numbered choices and how to reply."""
    lines = SETUP_LINES[question.language]
    labels = labels_of(question)
    numbered = [f"{number}. {label}" for number, label in enumerate(labels, start=1)]
    hint = lines.reply_hint.format(later=Voice(question.language).word(Word.LATER))
    return "\n".join([_heading(question), *numbered, hint])


def _heading(question: SetupQuestion) -> str:
    lines = SETUP_LINES[question.language]
    if not question.choices:
        return lines.language_question.format(count=STEP_COUNT)
    if len(question.choices) == 1:
        return lines.currency_question
    return lines.zone_question.format(default=CURRENCY_ZONES[Currency(question.choices[1])])


def options_of(question: SetupQuestion) -> tuple[str, ...]:
    """The codes this question's answers stand for, in the list's order."""
    return (LANGUAGES, CURRENCIES, TIME_ZONE_CODES)[len(question.choices)]


def labels_of(question: SetupQuestion) -> tuple[str, ...]:
    """The choices as the list shows them, in the order of `_options`."""
    if not question.choices:
        return tuple(LANGUAGE_NAMES[code] for code in LANGUAGES)
    if len(question.choices) == 1:
        bot_lines = replies.LINES[question.language]
        return tuple(currency_label(code, bot_lines) for code in CURRENCIES)
    cities = SETUP_LINES[question.language].zone_cities
    return tuple(f"{code} ({cities[code]})" for code in TIME_ZONE_CODES)


def currency_label(code: str, bot_lines: Lines) -> str:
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
    asked = _answered(question, number, context.state.clock())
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
    return [_closing(asked.language, _done_line(asked))]


def _answered(question: SetupQuestion, number: int, now: float) -> SetupQuestion:
    """The setup with answer `number` added, asked at `now`; a language answer becomes the
    language of the questions after it."""
    if not question.choices:
        language = LANGUAGES[number - 1]
        return SetupQuestion(now, language, (language,))
    choice = options_of(question)[number - 1]
    return SetupQuestion(now, question.language, (*question.choices, choice))


def _done_line(finished: SetupQuestion) -> str:
    language_code, currency, zone = finished.choices
    bot_lines = replies.LINES[finished.language]
    return SETUP_LINES[finished.language].done.format(
        language=LANGUAGE_NAMES[language_code],
        currency=currency_label(currency, bot_lines),
        zone=zone,
    )


async def _skip(context: ChatContext, user_id: str, question: SetupQuestion) -> list[str]:
    """ "nanti": as Telegram's "Later", the answers so far are kept and the setup is done."""
    context.state.forget_setup(user_id)
    await _is_saved(context, user_id, question.choices)
    return [_closing(question.language, SETUP_LINES[question.language].skipped)]


async def _is_saved(context: ChatContext, user_id: str, choices: tuple[str, ...]) -> bool:
    """Sends the answers so far to Ava. A refusal or an outage is logged, not raised: a 500
    makes WAHA send the message again, and the webhook answers that retry (it forgets the
    message was seen), which would be read as the next answer, since the setup has already
    moved on. A copy delivered at the same moment is dropped by the webhook."""
    try:
        await context.client.save_setup(user_id, setup_body(choices))
    except httpx.HTTPError as error:
        log.warning("whatsapp_setup_not_saved error_type=%s", type(error).__name__)
        return False
    return True


def setup_body(choices: tuple[str, ...]) -> dict[str, object]:
    """The answers so far as Ava's setup route takes them: Telegram's `answers` for the
    language and currency, and the zone chosen or, once a currency is, the zone it points
    to. `answers` reads a third answer as the summary's time, which the chat doesn't ask,
    so the zone goes in by its own key and the summary keeps Ava's default."""
    body = answers(list(choices[:2]))
    if len(choices) == STEP_COUNT:
        body["time_zone"] = choices[2]
    elif len(choices) == STEP_COUNT - 1:
        body["time_zone"] = CURRENCY_ZONES[Currency(choices[1])]
    return body


def _closing(language: Language, line: str) -> str:
    """The last reply: what happened, then how to use Yosan, in one message."""
    voice = Voice(language)
    welcome = voice.sign_up.welcome.format(edit=voice.word(Word.EDIT), help=voice.word(Word.HELP))
    return f"{line}\n\n{welcome}"
