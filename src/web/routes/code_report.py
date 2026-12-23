"""Reporting a sign-in code nobody asked for (D97), on the web back end.

POST /api/code-reports   the report page posts the token from its link; Ava pauses codes to
                         that inbox for a day, and the admin hears of it on Telegram

Every token gets the same answer, so the page says the same thanks to a used, expired or
made-up one. The admin's alert goes after the answer, so the answer's timing doesn't tell
a real token apart either. Nobody is signed in on this page, so there is no CSRF token:
`X-Requested-With: ava` proves the request came from Yosan's own page, as for signing in.
No Turnstile: a made-up token does nothing, and a real one is 256 random bits.

This route answers even while EMAIL_SIGNIN_ON is off: codes sent before it was switched
off still carry links, and a report sends nothing and tells nothing.
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.signin.code_reports import MAX_REPORT_TOKEN_LENGTH
from ava_client.email import CodeReportResponse
from bot.replies import code_report_notice
from web.sessions import from_ava_page
from web.state import NotifyAdmin, forwarded, web_state

router = APIRouter()
OK = 200


class CodeReportBody(BaseModel):
    """The token after the # of the email's "Report it" link."""

    token: str = Field(max_length=MAX_REPORT_TOKEN_LENGTH)


class CodeReportedResponse(BaseModel):
    """The same for every token: the page then says codes are paused for a day."""

    status: Literal["reported"] = "reported"


async def _tell_admin(notify_admin: NotifyAdmin, paused_until: datetime) -> None:
    await notify_admin(code_report_notice(paused_until), None)


@router.post(
    "/api/code-reports",
    dependencies=[Depends(from_ava_page)],
    response_model=CodeReportedResponse,
)
async def report_code(
    request: Request, body: CodeReportBody, background: BackgroundTasks
) -> CodeReportedResponse | JSONResponse:
    state = web_state(request)
    answer = await state.ava.call("POST", "/v1/email-code-reports", body=body.model_dump())
    if answer.status_code != OK:
        return forwarded(answer)
    reported: CodeReportResponse = answer.json()
    paused_until = reported["paused_until"]
    if paused_until is not None:
        background.add_task(_tell_admin, state.notify_admin, datetime.fromisoformat(paused_until))
    return CodeReportedResponse()
