"""Reporting a sign-in code nobody asked for (D97), into the reports inbox (D98). The web
back end calls it from the page the email's "Report it" link opens; people never call it.

POST /v1/email-code-reports   use a report token with the owner's description: the inbox's
                              codes pause for a day, and a code report waits for the admin

A real token answers with the report's reference (`reports/reference.py`), kept with the
report, which the page shows and the admin's inbox and the person's decision message use,
and alerts the admin after the answer has gone. A used, expired or made-up one answers
410: the token was never typed by anyone, so saying it's gone tells its holder nothing
about any address. A description that looks like a card or account number is refused (422)
whatever the token. While REPORTS_ON is off the route answers 404, and code emails carry
no link.

Each code email gets its token from `api/code_emails.py`.
"""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.api.report_models import ReportText
from ava.api.reports import REFUSAL_STATUS, reports_on_or_404
from ava.api.shared import state_of
from ava.reports.alert import ReportAlert, tell_admin
from ava.reports.inbox import count_new
from ava.reports.sending import ReportRefusedError
from ava.reports.vocabulary import ReportChannel, ReportKind
from ava.signin.code_reports import (
    MAX_REPORT_TOKEN_LENGTH,
    CodeReport,
    report_code,
)
from ava.signin.email_codes import email_code_key

router = APIRouter()
GONE = 410
LINK_GONE = "report_link_gone"  # used, expired or never made


class CodeReportBody(BaseModel):
    """The token from a report link, as the page read it after the #, and what the owner
    wrote about the code they didn't ask for."""

    token: str = Field(max_length=MAX_REPORT_TOKEN_LENGTH)
    text: ReportText


class CodeReportResponse(BaseModel):
    """The code report was filed."""

    status: Literal["reported"] = "reported"
    reference: str  # how the person and the admin name it, such as "3F2A6C"


@router.post("/v1/email-code-reports", response_model=CodeReportResponse)
async def report_email_code(
    request: Request, body: CodeReportBody, background: BackgroundTasks
) -> CodeReportResponse | JSONResponse:
    setup = reports_on_or_404(request)
    state = state_of(request)
    key = email_code_key(state.keys.master_key)
    report = CodeReport(body.token, body.text)
    async with state.engine.begin() as connection:
        try:
            filed = await report_code(connection, key, report, datetime.now(UTC), setup.app_version)
        except ReportRefusedError as refusal:
            status = REFUSAL_STATUS[refusal.reason]
            return JSONResponse({"detail": refusal.reason}, status_code=status)
        waiting = await count_new(connection)
    if filed is None:
        return JSONResponse({"detail": LINK_GONE}, status_code=GONE)
    alert = ReportAlert(filed.reference, ReportKind.CODE, ReportChannel.EMAIL, waiting)
    background.add_task(tell_admin, setup.alerts, alert)  # a sync send: a worker thread
    return CodeReportResponse(reference=filed.reference)
