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
"""

import unicodedata
from typing import Final

from ava.parsing.message import read_message
from bot.language import Language
from bot.newcomer_limit import PER_PERSON
from whatsapp.chat_state import ChatState
from whatsapp.context import Voice
from whatsapp.gateway import IncomingMessage
from whatsapp.newcomer_lines import NEWCOMER_LINES
from whatsapp.words import FALLBACK_LANGUAGE, WORDS, Typed, Word

# As long as a stranger's own share lasts (3 replies per 10 minutes): within it the summary
# is still near the top of their chat; after it, they may have scrolled away or left.
GUIDE_REMINDER_SECONDS: Final = PER_PERSON.get_expiry()


def looks_like_an_entry(message: IncomingMessage) -> bool:
    """A photo (most likely a receipt), or a text the rules read as money ("kopi 35rb");
    "halo" or "ya" is not. An unsure reading ("123") counts: it may be one. A mistyped code
    ("HUBUNGKAN 12345") doesn't: it was never meant to be saved."""
    if message.has_media:
        return True
    if message.text is None or _is_a_mistyped_code(message.text):
        return False
    return read_message(message.text) is not None


def _is_a_mistyped_code(text: str) -> bool:
    """The connect word, in any language, then only digits: a code with a digit too many or
    too few. read_word reads a right one; this one fell through to the guide."""
    # Folded as read_word folds a message (words.py), so a full-width or capitalised
    # connect word counts too.
    head, _, rest = unicodedata.normalize("NFKC", text).strip().lower().partition(" ")
    is_connect_word = any(head in spellings for spellings in WORDS[Word.CONNECT].values())
    return is_connect_word and rest.replace(" ", "").isdecimal()


def stranger_language(state: ChatState, whatsapp_id: str, typed: Typed | None) -> Language:
    """The language of a word they typed, else of the summary they were shown, else
    Indonesian: free text ("kopi 35rb") and Telegram's commands ("/help") name none."""
    if typed is not None and typed.names_language:
        return typed.language
    shown = state.agreement_shown_to(whatsapp_id)
    return shown.language if shown is not None else FALLBACK_LANGUAGE


def is_reminder_due(state: ChatState, whatsapp_id: str, language: Language) -> bool:
    """Whether the whole guide went to this chat in the last GUIDE_REMINDER_SECONDS, and
    the summary it showed, in this language, is still waiting for "setuju"."""
    since_guided = state.seconds_since_guided(whatsapp_id)
    shown = state.agreement_shown_to(whatsapp_id)
    if since_guided is None or shown is None or shown.is_terms_only:
        return False
    return since_guided < GUIDE_REMINDER_SECONDS and shown.language == language


def guide_text(voice: Voice, summary: str, has_sent_an_entry: bool) -> str:
    """The first reply: who Yosan is, the two ways in, the summary, and how to accept it."""
    lines = NEWCOMER_LINES[voice.language]
    agree, connect = _typed_words(voice)
    intro = f"{lines.intro}\n{lines.not_saved}" if has_sent_an_entry else lines.intro
    ways = lines.ways.format(agree=agree, connect=connect)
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
