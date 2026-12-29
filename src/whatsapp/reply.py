"""What one message gets back: its texts, and the notices among them (bug 139).

Above the answer go yesterday's summary and the notices Ava kept (`with_what_is_owed`);
under it, the username question (D144). The webhook sends the texts, and only once all of
them went are the notices marked told (due_notices.mark_told), so a reply that can't be
sent loses none of them. A lookup that fails only leaves its news out: the answer goes
out, and notices never read stay owed (bug 200). A 500 there made WAHA send the message
again, and a resent "ya" was told no draft waits, its entry already saved.
"""

import logging
from dataclasses import dataclass, replace

import httpx

from ava_client.whatsapp import ChatPersonJson
from bot.daily_summary import summary_message
from whatsapp import due_notices, first_setup, not_me
from whatsapp.context import ChatContext, Voice
from whatsapp.due_notices import OwedNotices
from whatsapp.formatting import as_whatsapp
from whatsapp.save_tips import with_tip_placed
from whatsapp.words import Word

log = logging.getLogger(__name__)
# What a lookup can fail with: Ava down or slow, a body that isn't JSON, or one of a shape
# this service doesn't know (an Ava newer or older than it).
LOOKUP_ERRORS: tuple[type[Exception], ...] = (httpx.HTTPError, ValueError, KeyError)


@dataclass(frozen=True)
class Reply:
    texts: list[str]
    owed: OwedNotices | None = None  # None: the texts carry no notice Ava kept


async def with_what_is_owed(
    context: ChatContext,
    person: ChatPersonJson,
    answered: list[str],
    voice: Voice,
    is_in_setup: bool,
) -> Reply:
    """Yesterday's summary and the notices Ava kept, above the answer. No summary while the
    first setup is answered, its last answer included: someone who joined just before
    midnight would get yesterday's numbers above the welcome (bug 155). It comes, unsent,
    with their next message."""
    summary = [] if is_in_setup else await _first_summary_or_none(context, person, voice)
    owed = await _owed_notices_or_none(context, str(person["user_id"]), voice)
    if owed is not None and first_setup.is_setting_up(context, str(person["user_id"])):
        owed = due_notices.without_username_question(owed)
    has_other_news = bool(summary) or (owed is not None and bool(owed.lines))
    answered = with_tip_placed(answered, has_other_news)  # D152
    if owed is None:
        return Reply(summary + answered)
    notices = due_notices.without_repeats(owed.lines, answered)
    answered = not_me.without_unasked(answered, bool(owed.opens), voice)
    return Reply(summary + notices + answered + owed.after_answer, owed)


async def _first_summary_or_none(
    context: ChatContext, person: ChatPersonJson, voice: Voice
) -> list[str]:
    try:
        return await _first_summary(context, person, voice)
    except LOOKUP_ERRORS as error:  # no message text: only what failed
        log.warning("whatsapp_summary_lookup_failed error_type=%s", type(error).__name__)
        return []


async def _owed_notices_or_none(
    context: ChatContext, user_id: str, voice: Voice
) -> OwedNotices | None:
    """None when nothing is owed, or when the notices couldn't be read: they come with the
    next reply, since only a handed-over reply marks them told."""
    try:
        return await due_notices.owed_notices(context, user_id, voice)
    except LOOKUP_ERRORS as error:
        log.warning("whatsapp_notices_lookup_failed error_type=%s", type(error).__name__)
        return None


async def _first_summary(context: ChatContext, person: ChatPersonJson, voice: Voice) -> list[str]:
    """Yesterday's numbers, marked sent as they're handed over: a send that then fails loses
    one day's summary, which beats sending it twice. Written before it is marked, so one that
    can't be written is never marked. Ava gives none to someone with Telegram, whose summary
    comes there at their chosen time."""
    summary = await context.whatsapp.first_summary(str(person["user_id"]))
    if summary is None:
        return []
    footer = voice.sign_up.summary_footer.format(summary_off=voice.word(Word.SUMMARY_OFF))
    text = as_whatsapp(summary_message(summary, replace(voice.bot, summary_footer=footer)))
    await context.client.summary_sent(str(person["user_id"]), str(summary["day"]))
    return [text]
