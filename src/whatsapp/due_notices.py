"""The notices a person gets with their next WhatsApp reply (D89, D92, D98, D106, D117, D142,
D144).

On Telegram the bot tells people at once. Yosan never writes first on WhatsApp (W1), so Ava
keeps what it would have said, and the person's next message brings it, in the bot's own
words. Someone with Telegram was told there, so Ava gives them only the decision on a plan's
payment and money sent back, which every channel tells (D141, D146).

Reading them marks nothing. Once every message of the reply was sent, the webhook calls
`mark_told`, which opens their "bukan saya" and tells Ava (bug 139). A reply that can't be
sent leaves them owed for the next message, and a crash in between tells them twice.
"""

import logging
from dataclasses import dataclass, field, replace
from typing import Final

import httpx

from ava_client.payments import PlanPayments
from ava_client.whatsapp_notices import PlanNoticeJson, ToldNoticesJson, WhatsAppNoticesJson
from bot.announcement_lines import announcement_message
from bot.ending_lines import ending_text
from bot.fix_notice import fix_notice
from bot.layout import day_label
from bot.plan_chat import opened_text, plan_notice
from bot.plan_lines import returned_text
from bot.plan_standing import is_opened
from bot.report_lines import reply_notice, report_lines_in
from bot.sheet_cards import lost_text
from bot.username_chat import question_text
from whatsapp import not_me
from whatsapp.asset_lines import WHATSAPP_ASSET_LINES
from whatsapp.context import ChatContext, Voice
from whatsapp.formatting import as_whatsapp
from whatsapp.not_me_questions import NotMeKind
from whatsapp.plan_sign_up_lines import sign_up_here
from whatsapp.sheet_lines import SHEET_LINES
from whatsapp.words import Word

log: Final = logging.getLogger("whatsapp.due_notices")


@dataclass(frozen=True)
class OwedNotices:
    """What one reply tells, in its words, and what to mark once it was sent."""

    user_id: str
    lines: list[str]
    told: ToldNoticesJson  # Ava's receipt, sent back as it came
    opens: list[NotMeKind]  # the "bukan saya" questions the lines open
    # What asks for a reply of its own, the username question (D144), goes under the
    # answer: after the setup's last answer it closes the welcome, and it never pushes an
    # entry's card down.
    after_answer: list[str] = field(default_factory=list[str])


async def owed_notices(context: ChatContext, user_id: str, voice: Voice) -> OwedNotices | None:
    """What Ava kept for this person, most urgent first: a pause, their plan's payment and
    its end, their holdings' deletion a day away, the admin's announcements, a lost Google
    Sheet, the admin's fixes and replies to reports, a password change, a web sign-in, then
    changed terms; and under the answer, the username question. None when nothing is owed."""
    due = await context.whatsapp.notices(user_id)
    if not context.is_assets_open:  # its words wouldn't work: it waits, still owed (D120)
        due["lost_sheet_at"] = due["told"]["lost_sheet_at"] = None
    security = not_me.security_notices(due, voice)
    # Ava writes it whole in their language, as plain text with "•" bullets: no as_whatsapp.
    terms = [] if due["terms_notice"] is None else [due["terms_notice"]]
    plan = await _decision(context, user_id, due["plan"], voice)
    plan += [
        returned_text(voice.language, each["months"], each["returned_on"])
        for each in due["returned_payments"]
    ]
    # An account opened again is told by the decision and the reminder: said once (D160).
    plan += without_repeats(_ending(due, voice), plan)
    urgent = _freeze_lines(due, voice) + plan + _deletion_reminder(due, voice)
    urgent += _announcements(due)
    lines = urgent + _lost_sheet(due, voice) + _from_the_admin(due, voice) + security.lines
    lines += terms
    after_answer = _username_question(due, voice)
    if not (lines or after_answer):
        return None
    return OwedNotices(user_id, lines, due["told"], security.opens, after_answer)


def without_username_question(owed: OwedNotices) -> OwedNotices:
    """While the first setup still has a question open, the username question waits for
    the welcome (D144), and isn't marked asked. Ava can't tell: each setup answer is saved
    as it comes, so it counts the setup done after the first."""
    if not owed.after_answer:
        return owed
    told = owed.told.copy()
    told["is_username_asked"] = False
    return replace(owed, told=told, after_answer=[])


async def mark_told(context: ChatContext, owed: OwedNotices) -> None:
    """The reply went: its questions open, and Ava marks the notices told. If Ava can't be
    told, they come again with the next reply; nothing is raised, since a retry of the
    whole message would repeat what was saved."""
    for kind in owed.opens:
        context.state.not_me.ask(owed.user_id, kind)
    try:
        await context.whatsapp.notices_told(owed.user_id, owed.told)
    except httpx.HTTPError as error:
        log.error("whatsapp_notices_not_marked error_type=%s", type(error).__name__)


def _freeze_lines(due: WhatsAppNoticesJson, voice: Voice) -> list[str]:
    """Paused or unpaused (D102), as Telegram says it; never the admin's reason."""
    if due["freeze_state"] is None:
        return []
    return [voice.bot.frozen if due["freeze_state"] == "frozen" else voice.bot.unfrozen]


async def _decision(
    context: ChatContext, user_id: str, decision: PlanNoticeJson | None, voice: Voice
) -> list[str]:
    """The admin's decision on their payment. An approval that opened a frozen account asks
    for no code (D160)."""
    if decision is None:
        return []
    if decision["state"] == "approved" and await is_opened(PlanPayments(context.client), user_id):
        return [opened_text(voice.language, decision["starts_by"], decision["active_until"])]
    return plan_notice(decision, voice.language, context.support_email)


def _ending(due: WhatsAppNoticesJson, voice: Voice) -> list[str]:
    """Their plan ends in 3 days, today, or ended after the grace (D138), as Telegram says it."""
    reminder = due["plan_reminder"]
    if reminder is None:
        return []
    here = sign_up_here(voice.language)
    return [ending_text(reminder, voice.language, voice.word(Word.WEB), here)]


def _announcements(due: WhatsAppNoticesJson) -> list[str]:
    """The admin's words to everyone (D142), as Telegram shows them: the title in bold."""
    return [
        as_whatsapp(announcement_message(each["title"], each["body"]))
        for each in due["announcements"]
    ]


def _username_question(due: WhatsAppNoticesJson, voice: Voice) -> list[str]:
    """Choose a Yosan username (D144), answered with "username citra"; Ava asks again in
    a week while they have none."""
    question = due["username"]
    if question is None:
        return []
    return [question_text(question["suggestion"], question["is_reminder"], voice.language)]


def _deletion_reminder(due: WhatsAppNoticesJson, voice: Voice) -> list[str]:
    """Their holdings go within a day, as they asked (D57, D119)."""
    if due["holdings_deleted_on"] is None:
        return []
    day = day_label(due["holdings_deleted_on"], voice.bot)
    lines = WHATSAPP_ASSET_LINES[voice.language]
    return [lines.deletion_reminder.format(date=day, undo=voice.word(Word.UNDO))]


def _lost_sheet(due: WhatsAppNoticesJson, voice: Voice) -> list[str]:
    """Yosan can't write their Google Sheet any more (D62, D120), as Telegram says it."""
    if due["lost_sheet_at"] is None:
        return []
    return [lost_text(due["lost_sheet_reason"], SHEET_LINES[voice.language])]


def _from_the_admin(due: WhatsAppNoticesJson, voice: Voice) -> list[str]:
    """The admin's fixes to entries (D89), then their replies to reports (D98)."""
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


def without_repeats(notices: list[str], answered: list[str]) -> list[str]:
    """The notices the reply doesn't already say: a paused person's question is answered
    with the paused line itself, so the notice would only repeat it."""
    return [notice for notice in notices if notice not in answered]
