"""What one message gets back: its texts, and the notices among them (bug 139).

Above the answer go yesterday's summary and the notices Ava kept (`with_what_is_owed`);
under it, the username question (D144). The webhook sends the texts, and only once all of
them went are the notices marked told (due_notices.mark_told), so a reply that can't be
sent loses none of them.
"""

from dataclasses import dataclass, replace

from ava_client.whatsapp import ChatPersonJson
from bot.daily_summary import summary_message
from whatsapp import due_notices, first_setup, not_me
from whatsapp.context import ChatContext, Voice
from whatsapp.due_notices import OwedNotices
from whatsapp.formatting import as_whatsapp
from whatsapp.save_tips import with_tip_placed
from whatsapp.words import Word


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
    summary = [] if is_in_setup else await _first_summary(context, person, voice)
    owed = await due_notices.owed_notices(context, str(person["user_id"]), voice)
    if owed is not None and first_setup.is_setting_up(context, str(person["user_id"])):
        owed = due_notices.without_username_question(owed)
    has_other_news = bool(summary) or (owed is not None and bool(owed.lines))
    answered = with_tip_placed(answered, has_other_news)  # D152
    if owed is None:
        return Reply(summary + answered)
    notices = due_notices.without_repeats(owed.lines, answered)
    answered = not_me.without_unasked(answered, bool(owed.opens), voice)
    return Reply(summary + notices + answered + owed.after_answer, owed)


async def _first_summary(context: ChatContext, person: ChatPersonJson, voice: Voice) -> list[str]:
    """Yesterday's numbers, marked sent as they're handed over: a send that then fails loses
    one day's summary, which beats sending it twice. Ava gives none to someone with
    Telegram, whose summary comes there at their chosen time."""
    summary = await context.whatsapp.first_summary(str(person["user_id"]))
    if summary is None:
        return []
    await context.client.summary_sent(str(person["user_id"]), str(summary["day"]))
    footer = voice.sign_up.summary_footer.format(summary_off=voice.word(Word.SUMMARY_OFF))
    return [as_whatsapp(summary_message(summary, replace(voice.bot, summary_footer=footer)))]
