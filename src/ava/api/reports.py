"""Ava's report routes (D98): people sending reports and ideas, and the admin's inbox.

POST  /v1/people/{user_id}/reports       send one; the admin is alerted after the answer
GET   /v1/admin/reports?kind=&status=&reference=  the inbox, newest first, and the count
                                         of new ones; a reference finds one report
PATCH /v1/admin/reports/{report_id}      the status and the private note
POST  /v1/admin/reports/{report_id}/reply  one reply; says who to tell

All of them answer 404 while REPORTS_ON is off, so the feature doesn't exist until agreement
v8 names it. Sending runs the people gates as a read does: a pending, blocked or deleting
person, or one who owes the newest agreement, is refused. The admin routes need the admin's
key, as every admin route does (`api/people.py: admin_only`).
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Final

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from ava.api.people import admin_only
from ava.api.report_models import (
    InboxReportResponse,
    InboxResponse,
    ReplyBody,
    ReplySentResponse,
    ReportBody,
    ReportChangeBody,
    ReportSentResponse,
)
from ava.api.shared import CallerKey, ReportsSetup, plans_start_of, refusal_of, state_of
from ava.reports.alert import ReportAlert, tell_admin
from ava.reports.inbox import (
    InboxFilter,
    InboxRow,
    ReplyProblem,
    ReplyRefusedError,
    ReportChange,
    answer_report,
    change_report,
    count_new,
    list_reports,
)
from ava.reports.reference import typed_reference
from ava.reports.sending import NewReport, ReportRefusal, ReportRefusedError, send_report
from ava.reports.vocabulary import REASONED_REPLIES, REPLIES_FOR, ReportKind, ReportStatus
from ava.request.gates import Admission
from ava.settings import AvaSettings
from pipeline.alerts import alerts_from
from pipeline.settings import Settings as PipelineSettings

CREATED: Final = 201
REFUSAL_STATUS: Final[dict[ReportRefusal, int]] = {"sensitive_number": 422, "daily_limit": 429}
REPLY_STATUS: Final[dict[ReplyProblem, int]] = {
    "no_such_report": 404,
    "already_answered": 409,
    "reply_does_not_fit": 422,
    "reason_needed": 422,
    "reason_unused": 422,
    "sensitive_number": 422,
}
NOT_FOUND: Final = 404
MAX_TYPED_REFERENCE: Final = 16  # "#3F2A6C" with room for spaces; anything longer is no reference

router = APIRouter()
admin_router = APIRouter(prefix="/v1/admin/reports", dependencies=[Depends(admin_only)])


def reports_setup(settings: AvaSettings) -> ReportsSetup | None:
    """Reports' settings while REPORTS_ON is on; None while it's off."""
    if not settings.reports_on:
        return None
    return ReportsSetup(settings.app_version, alerts_from(PipelineSettings()))


def reports_on_or_404(request: Request) -> ReportsSetup:
    """Reports' settings, or the 404 of a route that doesn't exist while they're off."""
    setup = state_of(request).reports
    if setup is None:
        raise HTTPException(status_code=NOT_FOUND)
    return setup


@router.post("/v1/people/{user_id}/reports", status_code=CREATED, response_model=ReportSentResponse)
async def send(
    request: Request,
    user_id: uuid.UUID,
    body: ReportBody,
    background: BackgroundTasks,
    caller_key: CallerKey = None,
) -> ReportSentResponse | JSONResponse:
    setup = reports_on_or_404(request)
    report = NewReport(user_id, body.kind, body.text, body.channel, body.page)
    async with state_of(request).engine.begin() as connection:
        refused = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "correct",
            starts_on=plans_start_of(request),
        )
        if refused is not None:
            return refused
        try:
            filed = await send_report(connection, report, datetime.now(UTC), setup.app_version)
        except ReportRefusedError as refusal:
            status = REFUSAL_STATUS[refusal.reason]
            return JSONResponse({"detail": refusal.reason}, status_code=status)
        waiting = await count_new(connection)
    alert = ReportAlert(filed.reference, body.kind, body.channel, waiting)
    background.add_task(tell_admin, setup.alerts, alert)  # a sync send runs in a worker thread
    return ReportSentResponse(report_id=filed.report_id, reference=filed.reference)


def _inbox_report(row: InboxRow) -> InboxReportResponse:
    return InboxReportResponse(
        report_id=row.report_id,
        reference=row.reference,
        user_id=row.user_id,
        kind=row.kind,
        text=row.text,
        channel=row.channel,
        page=row.page,
        app_version=row.app_version,
        sent_at=row.sent_at,
        status=row.status,
        closed_at=row.closed_at,
        note=row.note,
        reply=row.reply,
        replied_at=row.replied_at,
        reason=row.reason,
        told_on=row.told_on,
        replies=list(REPLIES_FOR[row.kind]),
        reasoned_replies=[each for each in REPLIES_FOR[row.kind] if each in REASONED_REPLIES],
    )


@admin_router.get("", response_model=InboxResponse)
async def inbox(
    request: Request,
    kind: ReportKind | None = None,
    status: ReportStatus | None = None,
    reference: Annotated[str | None, Query(max_length=MAX_TYPED_REFERENCE)] = None,
) -> InboxResponse:
    """The inbox; `reference` finds one report as a person quoted it ("#3f2a6c")."""
    reports_on_or_404(request)
    chosen = InboxFilter(kind, status, typed_reference(reference) if reference else None)
    async with state_of(request).engine.connect() as connection:
        rows = await list_reports(connection, chosen)
        new_count = await count_new(connection)
    return InboxResponse(reports=[_inbox_report(row) for row in rows], new_count=new_count)


@admin_router.patch("/{report_id}", status_code=204)
async def change(request: Request, report_id: uuid.UUID, body: ReportChangeBody) -> None:
    reports_on_or_404(request)
    report_change = ReportChange(body.status, body.note)
    async with state_of(request).engine.begin() as connection:
        is_found = await change_report(connection, report_id, report_change, datetime.now(UTC))
    if not is_found:
        raise HTTPException(status_code=NOT_FOUND, detail="no_such_report")


@admin_router.post("/{report_id}/reply", response_model=ReplySentResponse)
async def reply(
    request: Request, report_id: uuid.UUID, body: ReplyBody
) -> ReplySentResponse | JSONResponse:
    reports_on_or_404(request)
    async with state_of(request).engine.begin() as connection:
        try:
            target = await answer_report(
                connection, report_id, body.reply, datetime.now(UTC), body.reason
            )
        except ReplyRefusedError as refusal:
            status = REPLY_STATUS[refusal.problem]
            return JSONResponse({"detail": refusal.problem}, status_code=status)
    return ReplySentResponse(
        user_id=target.user_id,
        reference=target.reference,
        kind=target.kind,
        reply=target.reply,
        reason=target.reason,
        telegram_user_id=target.telegram_user_id,
        language=target.language,
    )
