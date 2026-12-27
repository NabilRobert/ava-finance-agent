"""A WhatsApp-only person's password and sign-in notices, and their "bukan saya" (D92, D117).

When someone's password is changed on the web, or someone signs in there, Telegram people
get the bot's notice with a "Not me" button at once. Yosan never writes first on WhatsApp,
so a WhatsApp-only person is told with their next reply instead, from the notices Ava keeps
(ava/signin/password_notices.py, signin_notices.py).

Replying "bukan saya" to a sign-in signs every browser out. To a password change it also
removes the password, so whoever changed it can't come back with it; the email stays, and
the owner signs in with a code to set a new one. With both open, it does the second.
"""

from datetime import datetime

from ava_client.whatsapp import WhatsAppNoticesJson
from bot.signin_lines import signin_lines_in
from whatsapp.context import ChatContext, Voice
from whatsapp.words import Word


def security_lines(
    context: ChatContext, user_id: str, due: WhatsAppNoticesJson, voice: Voice
) -> list[str]:
    """The notices owed, each of which opens its "bukan saya"."""
    not_me = voice.word(Word.NOT_ME)
    told: list[str] = []
    if due["password_changed_at"] is not None:
        context.state.not_me.ask(user_id, "password")
        told.append(voice.own.sign_in_changed.format(not_me=not_me))
    if due["signed_in_at"] is not None:
        context.state.not_me.ask(user_id, "sign_in")
        time_format = signin_lines_in(voice.language).time_format
        since = datetime.fromisoformat(due["signed_in_at"]).strftime(time_format)
        told.append(voice.own.new_sign_in.format(time=since, not_me=not_me))
    return told


def without_unasked(
    context: ChatContext, user_id: str, answered: list[str], voice: Voice
) -> list[str]:
    """The answer, less "nothing to answer" when this very reply brings a notice: under it,
    that line would read as "nothing happened" (bug 81)."""
    if context.state.not_me.open_kind(user_id) is None:
        return answered
    return [line for line in answered if line != voice.own.not_me_unasked]


async def answer_not_me(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    """Does what the open notice's "bukan saya" does, and says what was done. Only as the
    answer to a notice: typed out of the blue, it would sign someone out by accident. The
    question closes once Ava has acted, so WAHA's retry after a failure still answers it."""
    questions = context.state.not_me
    kind = questions.open_kind(user_id)
    if kind is None:
        return [voice.own.not_me_unasked]
    if kind == "password":
        await context.whatsapp.remove_password_after_not_me(user_id)
        done = signin_lines_in(voice.language).reset_undone
    else:
        await context.whatsapp.end_sessions_after_not_me(user_id)
        done = voice.own.signed_out_everywhere.format(web=voice.word(Word.WEB))
    questions.close(user_id)
    return [done]
