"""The notices a WhatsApp-only person gets with their next reply (D89, D92, D98, D106, D117).

On Telegram the bot tells people at once. Yosan never writes first on WhatsApp (W1), so Ava
keeps what it would have said, and the person's next message brings it, in the bot's own
words. Someone with Telegram was told there, so WhatsApp tells them nothing.
"""

from ava_client.whatsapp import WhatsAppNoticesJson
from bot.fix_notice import fix_notice
from bot.report_lines import reply_notice, report_lines_in
from whatsapp import password_notice
from whatsapp.context import ChatContext, Voice


async def take_due_notices(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    """What Ava kept for this person, most urgent first: a pause, the admin's fixes and
    replies to reports, a password change, then changed terms. Ava marks them told."""
    if voice.has_web_link:
        return []
    due = await context.whatsapp.notices(user_id)
    password = password_notice.password_changed_lines(context, user_id, due, voice)
    # Ava writes it whole in their language, as plain text with "•" bullets: no as_whatsapp.
    terms = [] if due["terms_notice"] is None else [due["terms_notice"]]
    return _freeze_lines(due, voice) + _from_the_admin(due, voice) + password + terms


def _freeze_lines(due: WhatsAppNoticesJson, voice: Voice) -> list[str]:
    """Paused or unpaused (D102), as Telegram says it; never the admin's reason."""
    if due["freeze_state"] is None:
        return []
    return [voice.bot.frozen if due["freeze_state"] == "frozen" else voice.bot.unfrozen]


def _from_the_admin(due: WhatsAppNoticesJson, voice: Voice) -> list[str]:
    """The admin's fixes to entries (D89), then the fixed replies to reports (D98)."""
    fixes = [
        fix_notice(voice.bot, fix["transaction_name"], dict(fix["changes"]), fix["currency"])
        for fix in due["fixes"]
    ]
    report_lines = report_lines_in(voice.language)
    replies = [
        reply_notice(report_lines, each["reference"], each["kind"], each["reply"], each["reason"])
        for each in due["report_replies"]
    ]
    return fixes + replies


def notices_and_reply(notices: list[str], answered: list[str], voice: Voice) -> list[str]:
    """The notices, then the reply, without saying one thing twice: a paused person's
    question is already answered with the paused line, so the notice adds nothing."""
    new = [notice for notice in notices if notice not in answered]
    return new + password_notice.without_unasked_under_notice(answered, new, voice)
