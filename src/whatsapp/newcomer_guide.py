"""The guide a stranger's first message gets on WhatsApp, around the agreement's summary.

A chat no account owns hears, in ONE message: what Yosan is, that what they sent wasn't
saved (when it looked like an entry), the two ways in (reply "setuju", or connect an
account they have with "HUBUNGKAN <code>"), then the summary and the one step that accepts
it. One message, since the strangers' share counts replies: two per stranger would let
strangers use the whole sending pace, which is what gets a number banned (D70).

A stranger has at most 3 replies per 10 minutes (limits.py). The first carries the way in,
so a stranger who keeps typing has seen "setuju" before the share runs out, and "setuju" is
answered past the share anyway (conversation.py). The next ones, while that summary is
still remembered, are a short reminder: the summary sits just above in their chat, and
"setuju" accepts exactly that version. After 10 minutes, a restart, or in another
language, the whole guide is shown again.

Nothing here calls Ava: a stranger has no account to draft for, so "looked like an entry"
is the same rules Ava reads first (ava/parsing/message.py), and nothing is kept.

The guide's language is the person's: a word they typed that names one, else the web's
greeting (the page's "Chat on WhatsApp" types it in the page's language, bug 169), else the
summary they were shown, else Indonesian. The summary's language is then the account's.
"""

from typing import Final

from ava.parsing.message import read_message
from ava.parsing.typed_words import normal_word
from bot.language import Language, offered
from bot.newcomer_limit import PER_PERSON
from whatsapp.chat_state import ChatState
from whatsapp.context import Voice
from whatsapp.gateway import IncomingMessage
from whatsapp.newcomer_lines import NEWCOMER_LINES
from whatsapp.words import FALLBACK_LANGUAGE, Typed, Word

# As long as a stranger's own share lasts (3 replies per 10 minutes): within it the summary
# is still near the top of their chat; after it, they may have scrolled away or left.
GUIDE_REMINDER_SECONDS: Final = PER_PERSON.get_expiry()

# The first message the web's "Chat on WhatsApp" link types for someone new, per language:
# a copy of web/src/i18n/<language>/whatsapp.ts (whatsapp.chat.greeting), which
# tests/repo/test_whatsapp_greetings_match_web.py keeps the same.
WEB_GREETINGS: Final[dict[Language, str]] = {
    "id": "Halo Yosan",
    "en": "Hi Yosan",
    "ja": "こんにちは Yosan",
}
# A comma people add after the greeting's first word ("Hi, Yosan") counts as a space.
GREETING_COMMAS: Final = str.maketrans({",": " ", "、": " "})


def looks_like_an_entry(message: IncomingMessage) -> bool:
    """A photo (most likely a receipt), or a text the rules read as money ("kopi 35rb");
    "halo" or "ya" is not. An unsure reading ("123") counts: it may be one. A mistyped code
    ("HUBUNGKAN 12345") never gets here: read_word reads it as a connect attempt."""
    if message.has_media:
        return True
    if message.text is None:
        return False
    return read_message(message.text) is not None


def greeting_language(text: str | None) -> Language | None:
    """The language of the web's greeting, as people edit it: capitals, a final ! or ., a
    comma, full-width letters and extra spaces don't matter. None for any other message."""
    if text is None:
        return None
    typed = " ".join(normal_word(text).translate(GREETING_COMMAS).split())
    for language, greeting in WEB_GREETINGS.items():
        if typed == normal_word(greeting):
            return language
    return None


def stranger_language(
    state: ChatState, whatsapp_id: str, typed: Typed | None, text: str | None
) -> Language:
    """The language of a word they typed, else of the web's greeting, else of the summary
    they were shown, else Indonesian: free text ("kopi 35rb") and Telegram's commands
    ("/help") name none. The greeting wins over a summary shown before, as a word does.
    A language no longer offered names none (D154): "はい" or "こんにちは Yosan" is read as
    the word or greeting it is, and the chat goes on in Indonesian."""
    if typed is not None and typed.names_language and typed.language in offered():
        return typed.language
    greeted_in = greeting_language(text)
    if greeted_in is not None and greeted_in in offered():
        return greeted_in
    shown = state.agreement_shown_to(whatsapp_id)
    if shown is not None and shown.language in offered():
        return shown.language
    return FALLBACK_LANGUAGE


def is_reminder_due(state: ChatState, whatsapp_id: str, language: Language) -> bool:
    """Whether the whole guide went to this chat in the last GUIDE_REMINDER_SECONDS, and
    the summary it showed, in this language, is still waiting for "setuju"."""
    since_guided = state.seconds_since_guided(whatsapp_id)
    shown = state.agreement_shown_to(whatsapp_id)
    if since_guided is None or shown is None or shown.is_terms_only:
        return False
    return since_guided < GUIDE_REMINDER_SECONDS and shown.language == language


def guide_text(voice: Voice, summary: str, has_sent_an_entry: bool, offer: str | None) -> str:
    """The first reply: who Yosan is, what it costs (`offer`, None while plans have no start
    day, D160), the two ways in, the summary, and how to accept it."""
    lines = NEWCOMER_LINES[voice.language]
    agree, connect = _typed_words(voice)
    intro = f"{lines.intro}\n{lines.not_saved}" if has_sent_an_entry else lines.intro
    ways = lines.ways.format(agree=agree, connect=connect)
    if offer is not None:
        intro = f"{intro}\n\n{offer}"
    return f"{intro}\n\n{ways}\n\n{summary}\n\n{lines.start.format(agree=agree)}"


def reminder_text(voice: Voice, has_sent_an_entry: bool) -> str:
    """The next replies: both ways in again, short, with "not saved" when it applies."""
    lines = NEWCOMER_LINES[voice.language]
    agree, connect = _typed_words(voice)
    reminder = lines.reminder.format(agree=agree, connect=connect)
    return f"{lines.not_saved}\n{reminder}" if has_sent_an_entry else reminder


def claim_waiting_text(voice: Voice, has_sent_an_entry: bool) -> str:
    """While Ava holds a code this chat sent: "ya" connects it. Not the guide, whose
    "setuju" would sign a person who has an account up a second time."""
    lines = NEWCOMER_LINES[voice.language]
    waiting = lines.claim_waiting.format(yes=voice.word(Word.YES))
    return f"{lines.not_saved}\n{waiting}" if has_sent_an_entry else waiting


def _typed_words(voice: Voice) -> tuple[str, str]:
    """ "setuju" and "HUBUNGKAN" in the person's language, the connect word in capitals as
    Ava's connect message writes it."""
    return voice.word(Word.AGREE), voice.word(Word.CONNECT).upper()
