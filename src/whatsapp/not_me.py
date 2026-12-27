"""A WhatsApp-only person's email, password and sign-in notices, and their "bukan saya" (D92,
D117, bug 138b).

When someone's password is changed on the web, or someone signs in there, Telegram people
get the bot's notice with a "Not me" button at once. Yosan never writes first on WhatsApp,
so a WhatsApp-only person is told with their next reply instead, from the notices Ava keeps
(ava/signin/password_notices.py, signin_notices.py).

Replying "bukan saya" to a sign-in signs every browser out. To a password change it also
removes the password, so whoever changed it can't come back with it; the email stays, and
the owner signs in with a code to set a new one. To an email added or changed, it removes
that email and its password too. With several open, it does the strongest, which does all
the others do, and says what it did.
"""

from dataclasses import dataclass
from datetime import datetime

from ava_client.whatsapp_notices import WhatsAppNoticesJson
from bot.signin_lines import signin_lines_in
from whatsapp.context import ChatContext, Voice
from whatsapp.not_me_questions import NotMeKind
from whatsapp.words import Word


@dataclass(frozen=True)
class SecurityNotices:
    """The password and sign-in notices owed, and the "bukan saya" each opens once sent."""

    lines: list[str]
    opens: list[NotMeKind]


def security_notices(due: WhatsAppNoticesJson, voice: Voice) -> SecurityNotices:
    """The notices owed. Their questions open only once the reply went (due_notices.py):
    unsent, "bukan saya" would answer a notice the person never saw."""
    not_me = voice.word(Word.NOT_ME)
    told = SecurityNotices([], [])
    if due["email_set_at"] is not None:
        told.opens.append("email")
        told.lines.append(voice.own.email_changed.format(not_me=not_me))
    if due["password_changed_at"] is not None:
        told.opens.append("password")
        told.lines.append(voice.own.sign_in_changed.format(not_me=not_me))
    if due["signed_in_at"] is not None:
        told.opens.append("sign_in")
        time_format = signin_lines_in(voice.language).time_format
        since = datetime.fromisoformat(due["signed_in_at"]).strftime(time_format)
        told.lines.append(voice.own.new_sign_in.format(time=since, not_me=not_me))
    return told


def without_unasked(answered: list[str], brings_a_notice: bool, voice: Voice) -> list[str]:
    """The answer, less "nothing to answer" when this very reply brings a notice: under it,
    that line would read as "nothing happened" (bug 81)."""
    if not brings_a_notice:
        return answered
    return [line for line in answered if line != nothing_waiting(voice)]


def nothing_waiting(voice: Voice) -> str:
    """No notice open: says so without claiming nothing happened, and how to act (bug 143)."""
    return voice.own.not_me_unasked.format(web=voice.word(Word.WEB))


async def answer_not_me(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    """Does what the open notice's "bukan saya" does, and says what was done. Only as the
    answer to a notice: typed out of the blue, it would sign someone out by accident. The
    question closes once Ava has acted, so WAHA's retry after a failure still answers it."""
    questions = context.state.not_me
    kind = questions.open_kind(user_id)
    if kind is None:
        return [nothing_waiting(voice)]
    if kind == "email":
        await context.whatsapp.remove_email_after_not_me(user_id)
        done = signin_lines_in(voice.language).email_undone
    elif kind == "password":
        await context.whatsapp.remove_password_after_not_me(user_id)
        done = signin_lines_in(voice.language).reset_undone
    else:
        await context.whatsapp.end_sessions_after_not_me(user_id)
        done = voice.own.signed_out_everywhere.format(web=voice.word(Word.WEB))
    questions.close(user_id)
    return [done]
