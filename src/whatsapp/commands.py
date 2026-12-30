"""Telegram's commands as typed words on WhatsApp (D89): /delete, /undo, /summary, /new.

A WhatsApp-only person has no web or Telegram to leave from, so leaving works in the chat:
"hapus data" asks, as /delete does, and "ya" within 5 minutes asks Ava to delete everything
after its 3 days (the bot's deletion). "urungkan" keeps it all, as /undo, or keeps the
holdings when only they wait to be deleted (D119). Like the bot, these
work for anyone with an account, before the newest agreement too: deleting is how consent
is withdrawn (D35).

"ringkasan mati" and "ringkasan nyala" switch the daily summary, which such a person can't
reach on the Account page. "topik baru" starts Ask's memory afresh, as /new (D37).
"""

from ava_client.holdings import Holdings
from bot.frozen import read_frozen_response
from bot.holding_deletion_lines import DELETION_LINES
from bot.layout import day_label
from whatsapp.context import CHANNEL, ChatContext, Voice
from whatsapp.words import Typed, Word

LEAVING_WORDS = frozenset({Word.DELETE, Word.UNDO})
SUMMARY_WORDS = frozenset({Word.SUMMARY_OFF, Word.SUMMARY_ON})


async def leaving(
    context: ChatContext, user_id: str, typed: Typed | None, voice: Voice
) -> list[str] | None:
    """The reply to a deletion word, or to the answer after one; None for anything else.
    Any other message closes the question, so a later "ya" saves a draft as usual."""
    was_asked = context.state.take_delete_question(user_id)
    if typed is None:
        return None
    if typed.word is Word.DELETE:
        return [await _ask_to_delete(context, user_id, voice)]
    if typed.word is Word.UNDO:
        return await _undo(context, user_id, voice)
    if was_asked:
        return await _answer_to_delete(context, user_id, typed.word, voice)
    return None


async def _undo(context: ChatContext, user_id: str, voice: Voice) -> list[str] | None:
    """Keeps everything, or else the holdings. None: they have an agreement to accept first,
    which the caller shows, rather than hear there is nothing to undo."""
    if await context.client.undo_delete(user_id):
        return [voice.bot.undone]
    is_undone = await Holdings(context.client, CHANNEL).undo_deletion(user_id)
    if is_undone is None:
        return None
    if is_undone:
        return [DELETION_LINES[voice.language].undone]
    return [voice.bot.nothing_to_undo]


async def _ask_to_delete(context: ChatContext, user_id: str, voice: Voice) -> str:
    asked = [voice.bot.delete_question, voice.bot.delete_note]
    if await context.client.keeps_payment_records(user_id):  # they paid for a plan (D145)
        asked.append(voice.bot.delete_keeps_payments)
    context.state.ask_to_delete(user_id)
    confirm = voice.sign_up.delete_confirm.format(yes=voice.word(Word.YES))
    return "\n".join([*asked, confirm])


async def _answer_to_delete(
    context: ChatContext, user_id: str, word: Word, voice: Voice
) -> list[str] | None:
    """ "ya" deletes and "batal" doesn't; any other word is taken as itself."""
    if word is Word.YES:
        return [await _delete(context, user_id, voice)]
    if word is Word.CANCEL:
        return [voice.bot.delete_not_done]
    return None


async def _delete(context: ChatContext, user_id: str, voice: Voice) -> str:
    pending = await context.client.delete_me(user_id)
    day = day_label(str(pending["delete_after"]), voice.bot)
    return voice.sign_up.deletion_pending.format(day=day, undo=voice.word(Word.UNDO))


async def answer_command(
    context: ChatContext, user_id: str, word: Word, voice: Voice
) -> list[str] | None:
    """The reply to a summary switch, a new topic, or a closed /sheet; None for any
    other word, which the caller answers itself."""
    if word in SUMMARY_WORDS:
        return [await switch_summary(context, user_id, word, voice)]
    if word is Word.NEW_TOPIC:
        return await start_new_topic(context, user_id, voice)
    if word is Word.SHEET:  # only while assets are closed; open, assets.py answers it
        return [voice.own.not_on_whatsapp]
    return None


async def switch_summary(context: ChatContext, user_id: str, word: Word, voice: Voice) -> str:
    is_on = word is Word.SUMMARY_ON
    await context.client.set_daily_summary(user_id, is_on)
    if is_on:
        return voice.sign_up.summary_on
    return voice.sign_up.summary_off.format(summary_on=voice.word(Word.SUMMARY_ON))


async def start_new_topic(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    """Ask answers from here without the earlier questions, as the bot's /new: a frozen
    account hears the frozen line (D102, D160), and any other failure nothing, as on Telegram."""
    response = await context.client.new_topic(user_id, CHANNEL)
    if response.is_success:
        return [voice.bot.new_topic]
    frozen = read_frozen_response(response)
    return [] if frozen is None else [frozen.line(voice.chat)]
