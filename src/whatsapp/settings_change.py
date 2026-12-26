"""The settings word on WhatsApp (D113): the first setup's three questions again, any time.

A WhatsApp-only person can't reach the web, and Telegram has no settings command either
(there it's done on the web through /web), so "pengaturan" asks the first setup's questions
(first_setup.py) again: the language, the home currency and the time zone, each with the
value it has now. Unlike the first setup, nothing is saved until the last answer:
- "lewati" keeps a value as it is, and keeping all three changes nothing;
- "batal" leaves at any question with nothing changed;
- an entry (a photo, or text with a digit) closes it, says nothing was changed, and is
  recorded as usual;
- other typed words ("bantuan") are answered as usual and leave it open;
- a question unanswered for 10 minutes closes with nothing changed (chat_state.py).
The answers go to Ava's setup route, as on Telegram and the web: only the values that
changed, so a kept language isn't marked chosen. A currency change follows the web's
Account page exactly: allowed at once, only new entries follow it, nothing is converted.
"""

import logging
from dataclasses import replace
from typing import Final

import httpx

from ava_client.whatsapp import ChatPersonJson
from bot import replies
from bot.language import LANGUAGES, Language
from bot.setup import LANGUAGE_NAMES
from whatsapp.chat_state import SetupQuestion
from whatsapp.context import ChatContext, Voice
from whatsapp.first_setup import (
    STEP_COUNT,
    currency_label,
    labels_of,
    options_of,
    read_message,
    zone_codes_of,
)
from whatsapp.gateway import IncomingMessage
from whatsapp.settings_lines import SETTINGS_LINES, SettingsLines
from whatsapp.setup_lines import SETUP_LINES
from whatsapp.words import Typed, Word

log: Final = logging.getLogger(__name__)

# Ava's setup route's key for each answer, in the questions' order (api/setup.py).
SETUP_KEYS: Final = ("language", "home_currency", "time_zone")
NO_ZONE: Final = ""  # the current zone, when it isn't one the setup offers


def start_settings(context: ChatContext, user_id: str, person: ChatPersonJson, voice: Voice) -> str:
    """Opens the questions with the person's values now; the first question."""
    current = (voice.language, person["home_currency"], person["time_zone"] or NO_ZONE)
    question = SetupQuestion(context.state.clock(), voice.language, current=current)
    context.state.ask_setup(user_id, question)
    return question_text(question)


def _open_settings(context: ChatContext, user_id: str) -> SetupQuestion | None:
    """The settings question open for this person; None for none, or the first setup's."""
    question = context.state.setup_of(user_id)
    return question if question is not None and question.current else None


def close_for_entry(
    context: ChatContext, user_id: str, message: IncomingMessage, typed: Typed | None
) -> list[str]:
    """An entry while a question is open closes it unchanged: the line saying so, which goes
    above the entry's own reply; [] when no question is open or this isn't an entry."""
    question = _open_settings(context, user_id)
    if question is None or typed is not None:
        return []
    if read_message(message, labels_of(question), zone_codes_of(question)).kind != "entry":
        return []
    context.state.forget_setup(user_id)
    return [_unchanged_lines(question).cancelled]


def _language_before(question: SetupQuestion) -> Language:
    """The language the person had. Nothing was changed when the questions close early, so
    that is the language to say it in, not one picked on the way: a "batal" after choosing
    Japanese is answered in Indonesian."""
    for language in LANGUAGES:
        if language == question.current[0]:
            return language
    return question.language


def _unchanged_lines(question: SetupQuestion) -> SettingsLines:
    return SETTINGS_LINES[_language_before(question)]


async def reply_in_settings(
    context: ChatContext, user_id: str, message: IncomingMessage, typed: Typed | None
) -> list[str] | None:
    """The reply while a settings question is open; None for no question, an entry (see
    close_for_entry), or a typed word other than "lewati" and "batal", answered as usual."""
    question = _open_settings(context, user_id)
    if question is None:
        return None
    now = context.state.clock()
    if typed is not None and typed.word is Word.CANCEL:
        context.state.forget_setup(user_id)
        return [_unchanged_lines(question).cancelled]
    if typed is not None:
        is_skip = typed.word is Word.SKIP
        return await _move_on(context, user_id, _kept(question, now)) if is_skip else None
    reading = read_message(message, labels_of(question), zone_codes_of(question))
    if reading.kind == "entry":
        return None
    if reading.kind == "answer":
        return await _move_on(context, user_id, _answered(question, reading.number, now))
    lines = SETUP_LINES[question.language]
    problem = lines.off_list.format(number=reading.number)
    if reading.kind != "off_list":
        problem = lines.not_an_answer
    return [f"{problem}\n\n{question_text(question)}"]


def _answered(question: SetupQuestion, number: int, now: float) -> SetupQuestion:
    """The question with answer `number` added; a language becomes the next questions'."""
    if not question.choices:
        language = LANGUAGES[number - 1]
        return replace(question, asked_at=now, language=language, choices=(language,))
    choice = options_of(question)[number - 1]
    return replace(question, asked_at=now, choices=(*question.choices, choice))


def _kept(question: SetupQuestion, now: float) -> SetupQuestion:
    """ "lewati": this question's value now is its answer."""
    step = len(question.choices)
    choices = (*question.choices, question.current[step])
    return replace(question, asked_at=now, choices=choices, kept=(*question.kept, step))


async def _move_on(context: ChatContext, user_id: str, asked: SetupQuestion) -> list[str]:
    """The next question, or, after the last, the change saved and what it is now."""
    if len(asked.choices) < STEP_COUNT:
        context.state.ask_setup(user_id, asked)
        return [question_text(asked)]
    context.state.forget_setup(user_id)
    lines = SETTINGS_LINES[asked.language]
    # Every answer goes to Ava, the same value too: a language picked by its number is
    # chosen (`language_chosen`), which Telegram then keeps to. A kept one isn't sent.
    answered = {
        key: choice
        for step, (key, choice) in enumerate(zip(SETUP_KEYS, asked.choices, strict=True))
        if step not in asked.kept
    }
    if not answered:
        return [lines.unchanged]
    try:
        await context.client.save_setup(user_id, answered)
    except httpx.HTTPError as error:
        log.warning("whatsapp_settings_not_saved error_type=%s", type(error).__name__)
        return [_not_saved(asked)]
    language, currency, zone = (_shown(asked, step) for step in range(STEP_COUNT))
    return [lines.saved.format(language=language, currency=currency, zone=zone)]


def _not_saved(asked: SetupQuestion) -> str:
    language = _language_before(asked)
    settings = Voice(language).word(Word.SETTINGS)
    return SETTINGS_LINES[language].not_saved.format(settings=settings)


def question_text(question: SetupQuestion) -> str:
    """The next question with the value it has now, its numbered choices and the reply hint."""
    lines = SETTINGS_LINES[question.language]
    step = len(question.choices)
    heading = _headings(lines)[step].format(
        step=step + 1, count=STEP_COUNT, current=_shown(question, step, is_current=True)
    )
    numbered = [f"{number}. {label}" for number, label in enumerate(labels_of(question), 1)]
    voice = Voice(question.language)
    hint = lines.reply_hint.format(skip=voice.word(Word.SKIP), cancel=voice.word(Word.CANCEL))
    return "\n".join([heading, *numbered, hint])


def _headings(lines: SettingsLines) -> tuple[str, str, str]:
    return lines.language_question, lines.currency_question, lines.zone_question


def _shown(question: SetupQuestion, step: int, is_current: bool = False) -> str:
    """Question `step`'s value as its list shows it: the one it has now (`is_current`), or
    the answer given."""
    if step == 0:  # the questions are asked in the language: the answer, or the one now
        return LANGUAGE_NAMES[question.language]
    value = question.current[step] if is_current else question.choices[step]
    if step == 1:
        return currency_label(value, replies.LINES[question.language])
    if value == NO_ZONE:
        return SETTINGS_LINES[question.language].no_zone
    return f"{value} ({SETUP_LINES[question.language].zone_cities[value]})"
