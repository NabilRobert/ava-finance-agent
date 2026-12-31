"""The notices a WhatsApp-only person is owed with their next reply (D89, D92, D98, D106, D117,
D120, bug 138b).

GET  /v1/people/{user_id}/whatsapp/notices        what is owed now, and a receipt of it
POST /v1/people/{user_id}/whatsapp/notices/told   the receipt, once the reply went

Yosan never writes first on WhatsApp, so what the bot would push on Telegram waits for the
person's next message. Reading marks nothing: the service sends the receipt back only after
every message of the reply was sent, so a failed send leaves the notices owed (bug 139). A
crash between the send and the receipt tells them twice, which beats losing them. One
chat's messages are handled one at a time (whatsapp/webhook.py), so two at once can't both
read the same notice before it is marked.

The terms notice comes as the whole message, so the service needn't know the agreement's
texts or the web's address.

Someone with Telegram beside WhatsApp was told of everything there at once, so here they are
owed only what is told on every channel: the decision on their plan's payment (D141) and
money sent back (D146).
"""

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, Request, Response
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.chat_notice import mark_whatsapp_notice_told, owed_whatsapp_notice
from ava.api.announcement_chats import chat_shown
from ava.api.plan_reminders import PlanReminderJson, keep_reminder_told
from ava.api.shared import plans_start_of, state_of
from ava.api.whatsapp_models import (
    DueFixResponse,
    DueReplyResponse,
    PlanNoticeResponse,
    ReturnedPaymentResponse,
    ToldNotices,
    UsernameQuestionResponse,
    WhatsAppNoticesResponse,
)
from ava.bell.deliveries import mark_told_on_whatsapp, whatsapp_owed
from ava.holdings.deletion import mark_deletion_told, owed_deletion_reminder
from ava.payments.notices import (
    PlanNotice,
    ReturnNotice,
    mark_plan_notice_told,
    mark_returns_told,
    owed_plan_notice,
    owed_return_notices,
)
from ava.people.freeze_notices import mark_freeze_told, owed_freeze_notice
from ava.people.username_notices import UsernameQuestion, mark_asked, owed_on_whatsapp
from ava.plans.named_days import named_days_of
from ava.plans.reminder_reads import owed_whatsapp_reminder
from ava.reports.notices import mark_replies_told, owed_replies
from ava.sheet.notices import mark_told as mark_lost_sheet_told
from ava.sheet.notices import owed_lost_sheet
from ava.signin.email_notices import mark_email_notice_told, owed_email_notice
from ava.signin.password_notices import mark_password_notice_told, owed_password_notice
from ava.signin.signin_notices import mark_signin_notice_told, owed_signin_notice
from ava.whatsapp.notices import has_telegram, mark_fixes_told, owed_fixes

router = APIRouter()
NO_CONTENT = 204


@router.get("/v1/people/{user_id}/whatsapp/notices", response_model=WhatsAppNoticesResponse)
async def notices(request: Request, user_id: uuid.UUID) -> WhatsAppNoticesResponse:
    state = state_of(request)
    async with state.engine.connect() as connection:
        starts_on = plans_start_of(request)
        plan = await owed_plan_notice(connection, user_id, datetime.now(UTC), starts_on)
        returns = await owed_return_notices(connection, user_id)
        if await has_telegram(connection, user_id):
            return _only_the_payments(plan, returns)
        freeze_state = await owed_freeze_notice(connection, user_id)
        fixes = await owed_fixes(connection, user_id)
        password_changed_at = await owed_password_notice(connection, user_id)
        email_set_at = await owed_email_notice(connection, user_id)
        signed_in_at = await owed_signin_notice(connection, user_id)
        reminder = await owed_deletion_reminder(connection, user_id, datetime.now(UTC))
        replies = await owed_replies(connection, user_id)
        terms = await owed_whatsapp_notice(connection, user_id, state.web_url)
        lost_sheet = await owed_lost_sheet(
            connection, user_id, datetime.now(UTC), starts_on=starts_on
        )
        ending = await _owed_plan_reminder(connection, user_id, starts_on)
        announcements = await whatsapp_owed(
            connection, user_id, datetime.now(UTC), starts_on=starts_on
        )
        username = await owed_on_whatsapp(
            connection, user_id, datetime.now(UTC), starts_on=starts_on
        )
    told = ToldNotices(
        freeze_state=freeze_state,
        fix_ids=fixes.fix_ids,
        report_ids=replies.report_ids,
        password_changed_at=password_changed_at,
        email_set_at=email_set_at,
        signed_in_at=signed_in_at,
        holdings_delete_after=None if reminder is None else reminder.delete_after,
        lost_sheet_at=None if lost_sheet is None else lost_sheet.lost_at,
        terms_version=None if terms is None else terms.version,
        plan_due_at=None if plan is None else plan.due_at,
        returned_request_ids=[each.request_id for each in returns],
        plan_reminder=ending,
        announcement_ids=[each.announcement_id for each in announcements],
        is_username_asked=username is not None,
    )
    return WhatsAppNoticesResponse(
        freeze_state=freeze_state,
        fixes=[DueFixResponse.model_validate(fix) for fix in fixes.fixes],
        password_changed_at=password_changed_at,
        email_set_at=email_set_at,
        signed_in_at=signed_in_at,
        holdings_deleted_on=None if reminder is None else reminder.delete_on,
        lost_sheet_at=None if lost_sheet is None else lost_sheet.lost_at,
        lost_sheet_reason=None if lost_sheet is None else lost_sheet.reason,
        report_replies=[
            DueReplyResponse(
                reference=each.reference, kind=each.kind, reply=each.reply, reason=each.reason
            )
            for each in replies.replies
        ],
        terms_notice=None if terms is None else terms.text,
        plan=_plan_response(plan),
        returned_payments=_returned_responses(returns),
        plan_reminder=told.plan_reminder,
        announcements=[chat_shown(each) for each in announcements],
        username=_username_response(username),
        told=told,
    )


async def _owed_plan_reminder(
    connection: AsyncConnection, user_id: uuid.UUID, starts_on: date | None
) -> PlanReminderJson | None:
    now = datetime.now(UTC)
    owed = await owed_whatsapp_reminder(connection, user_id, now)
    if owed is None:
        return None
    return PlanReminderJson.of(owed, await named_days_of(connection, user_id, now, starts_on))


def _plan_response(plan: PlanNotice | None) -> PlanNoticeResponse | None:
    if plan is None:
        return None
    return PlanNoticeResponse(
        state=plan.state,
        code=plan.code,
        reason=plan.reason,
        active_until=plan.active_until,
        starts_by=plan.starts_by,
        deleted_on=plan.deleted_on,
    )


def _returned_responses(returns: list[ReturnNotice]) -> list[ReturnedPaymentResponse]:
    return [
        ReturnedPaymentResponse(months=each.months, returned_on=each.returned_on)
        for each in returns
    ]


def _only_the_payments(
    plan: PlanNotice | None, returns: list[ReturnNotice]
) -> WhatsAppNoticesResponse:
    return WhatsAppNoticesResponse(
        plan=_plan_response(plan),
        returned_payments=_returned_responses(returns),
        told=ToldNotices(
            plan_due_at=None if plan is None else plan.due_at,
            returned_request_ids=[each.request_id for each in returns],
        ),
    )


@router.post("/v1/people/{user_id}/whatsapp/notices/told", status_code=NO_CONTENT)
async def notices_told(request: Request, user_id: uuid.UUID, body: ToldNotices) -> Response:
    """Each mark is cleared only if it is still the one that was read: a newer password
    change, email change, holdings deletion, lost sheet, terms version or pause change
    since stays owed."""
    async with state_of(request).engine.begin() as connection:
        if body.freeze_state is not None:
            await mark_freeze_told(connection, user_id, body.freeze_state, datetime.now(UTC))
        await mark_fixes_told(connection, user_id, body.fix_ids)
        if body.password_changed_at is not None:
            await mark_password_notice_told(connection, user_id, body.password_changed_at)
        if body.email_set_at is not None:
            await mark_email_notice_told(connection, user_id, body.email_set_at)
        if body.signed_in_at is not None:
            await mark_signin_notice_told(connection, user_id, body.signed_in_at)
        if body.holdings_delete_after is not None:
            now = datetime.now(UTC)
            await mark_deletion_told(connection, user_id, body.holdings_delete_after, now)
        await mark_replies_told(connection, user_id, body.report_ids)
        if body.terms_version is not None:
            await mark_whatsapp_notice_told(connection, user_id, body.terms_version)
        if body.lost_sheet_at is not None:
            await mark_lost_sheet_told(connection, user_id, body.lost_sheet_at)
        await _mark_plan_and_later_notices(connection, user_id, body)
    return Response(status_code=NO_CONTENT)


async def _mark_plan_and_later_notices(
    connection: AsyncConnection, user_id: uuid.UUID, body: ToldNotices
) -> None:
    """The plan's notices and reminder, announcements and the username question: split
    from notices_told to keep each function's branches few."""
    now = datetime.now(UTC)
    if body.plan_due_at is not None:
        await mark_plan_notice_told(connection, user_id, body.plan_due_at)
    await mark_returns_told(connection, user_id, body.returned_request_ids)
    if body.plan_reminder is not None:
        await keep_reminder_told(connection, user_id, body.plan_reminder, now)
    await mark_told_on_whatsapp(connection, user_id, body.announcement_ids, now)
    if body.is_username_asked:
        await mark_asked(connection, user_id, now)


def _username_response(question: UsernameQuestion | None) -> UsernameQuestionResponse | None:
    if question is None:
        return None
    return UsernameQuestionResponse(
        suggestion=question.suggestion, is_reminder=question.is_reminder
    )
