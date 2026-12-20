"""A WhatsApp-only person's password notice and their "Not me" (D92).

When someone's password is changed on the web, Telegram people get the bot's notice with a
"Not me" button at once. Yosan never writes first on WhatsApp, so a WhatsApp-only person is
told with their next reply instead, from the notices Ava keeps (ava/signin/password_notices.py).
Replying "bukan saya" then ends every web session and removes the password, so whoever
changed it is out; the email stays, and the owner signs in with a code to set a new one.
"""

from ava_client.whatsapp import WhatsAppNoticesJson
from bot.signin_lines import signin_lines_in
from whatsapp.context import ChatContext, Voice
from whatsapp.words import Word


def password_changed_lines(
    context: ChatContext, user_id: str, due: WhatsAppNoticesJson, voice: Voice
) -> list[str]:
    """The notice, when a change is owed, which opens the "Not me" question."""
    if due["password_changed_at"] is None:
        return []
    context.state.ask_not_me(user_id)
    return [voice.own.sign_in_changed.format(not_me=voice.word(Word.NOT_ME))]


def without_unasked_under_notice(answered: list[str], pushed: list[str], voice: Voice) -> list[str]:
    """The answer, less "nothing to answer" when the same reply brings the notice: under it,
    that line would read as "no password changed" (bug 81)."""
    told = voice.own.sign_in_changed.format(not_me=voice.word(Word.NOT_ME))
    if told not in pushed:
        return answered
    return [line for line in answered if line != voice.own.not_me_unasked]


async def remove_password_after_not_me(
    context: ChatContext, user_id: str, voice: Voice
) -> list[str]:
    """Signs out every browser and removes the password, but only as the answer to a
    notice: typed out of the blue, "bukan saya" would sign someone out by accident."""
    if not context.state.take_not_me_question(user_id):
        return [voice.own.not_me_unasked]
    await context.whatsapp.remove_password_after_not_me(user_id)
    return [signin_lines_in(voice.language).reset_undone]
