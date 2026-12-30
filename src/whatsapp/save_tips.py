"""WhatsApp's side of the tips under a saved entry (D152): which ones it can show, each
one's word from WhatsApp's own word table, and where the tip ends up in the reply.

Ava picks the tip when the entry is saved (ava/entries/chat_tips.py). One extra thing at a
time is enough, so when yesterday's summary or a notice is owed, drafts.save offers no
tips at all (`has_news_waiting`), and Ava keeps none as shown: the day's tip can still come
with a later save, as it must for someone whose morning summary comes with a "ya". Ava's
tip comes back as a `TipText`, which reply.with_what_is_owed joins to the saved card, so it
is part of that message and never one of its own, or drops if news turned up after all.
"""

import logging
from typing import Final

import httpx

from ava.entries.chat_tip_kinds import ChatTip
from bot.tip_lines import TIP_EXAMPLES, chat_offers, tip_line
from whatsapp import due_notices
from whatsapp.context import ChatContext, Voice
from whatsapp.words import Word

log = logging.getLogger(__name__)

TIP_WORDS: Final[dict[ChatTip, Word]] = {
    ChatTip.WEB: Word.WEB,
    ChatTip.THIS_MONTH: Word.THIS_MONTH,
    ChatTip.LEFT: Word.LEFT,
    ChatTip.BY_CATEGORY: Word.BY_CATEGORY,
    ChatTip.CHANGE_CATEGORY: Word.EDIT,  # "ubah", then the category's number
    ChatTip.DAILY_SUMMARY: Word.SUMMARY_ON,
    ChatTip.ASSETS: Word.ASSETS,
    ChatTip.SHEET: Word.SHEET,
    ChatTip.REPORT: Word.REPORT,
    ChatTip.HELP: Word.HELP,
}  # the other day's and the saving tips' show an example (TIP_EXAMPLES), the photo's no word


class TipText(str):
    """A tip among a reply's texts, so the reply can tell it from the rest: joined to the
    text above it, or dropped."""

    __slots__ = ()


def offered_tips(context: ChatContext) -> list[str]:
    return chat_offers(context.is_assets_open, context.is_reports_on)


async def has_news_waiting(context: ChatContext, user_id: str, voice: Voice) -> bool:
    """Whether this reply will bring yesterday's summary or a notice. Both are only read
    here: they are handed over, and marked, by reply.with_what_is_owed.

    It runs before the save, with the draft already taken, so a lookup that fails counts
    as news: no tips are offered and the save goes on (bug 199). A tip is never worth a
    save."""
    try:
        if await context.whatsapp.first_summary(user_id) is not None:
            return True
        owed = await due_notices.owed_notices(context, user_id, voice)
    except (httpx.HTTPError, ValueError, KeyError) as error:  # ValueError: not JSON
        log.warning("whatsapp_tip_lookup_failed error_type=%s", type(error).__name__)
        return True
    return owed is not None and bool(owed.lines)


def _word(tip: ChatTip, voice: Voice) -> str:
    examples = TIP_EXAMPLES.get(tip)
    if examples is not None:
        return examples[voice.language]
    word = TIP_WORDS.get(tip)
    return "" if word is None else voice.word(word)


def whatsapp_tip(tip: object, voice: Voice) -> list[str]:
    """The tip Ava sent with the save, worded for WhatsApp; none when there is none, or one
    this service doesn't know (a newer Ava)."""
    known = {str(each): each for each in ChatTip}
    if not isinstance(tip, str) or tip not in known:
        return []
    return [TipText(tip_line(known[tip], voice.language, _word(known[tip], voice)))]


def with_tip_placed(texts: list[str], has_other_news: bool) -> list[str]:
    """The texts with each tip joined to the one above it, or dropped when the reply already
    brings a summary or a notice."""
    placed: list[str] = []
    for text in texts:
        if not isinstance(text, TipText):
            placed.append(text)
        elif placed and not has_other_news:
            placed[-1] = f"{placed[-1]}\n\n{text}"
    return placed
