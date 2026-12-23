"""Reporting a sign-in code nobody asked for (D97), on the web back end.

POST /api/code-reports   the report page posts the token from its link and the owner's
                         description; Yosan pauses codes to that inbox for a day and files
                         a code report in the admin's reports inbox (D98)

Every token gets the same answer, so the page says the same thanks to a used, expired or
made-up one; Yosan alerts the admin only for a real one, after the answer has gone. Nobody
is signed in on this page, so there is no CSRF token: `X-Requested-With: ava` proves the
request came from Yosan's own page, as for signing in. No Turnstile: a made-up token does
nothing, and a real one is 256 random bits.

While REPORTS_ON is off the route answers 404 before calling Yosan, as the other report
routes do: code emails then carry no "Report it" link (D97 waits for agreement v8).
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.signin.code_reports import MAX_REPORT_TOKEN_LENGTH
from web.sessions import from_ava_page
from web.state import forwarded, web_state

router = APIRouter()
NOT_FOUND = 404


class CodeReportBody(BaseModel):
    """The token after the # of the email's "Report it" link, and what the owner wrote;
    Yosan checks the text's length."""

    token: str = Field(max_length=MAX_REPORT_TOKEN_LENGTH)
    text: str


@router.post("/api/code-reports", dependencies=[Depends(from_ava_page)])
async def report_code(request: Request, body: CodeReportBody) -> JSONResponse:
    state = web_state(request)
    if not state.settings.reports_on:
        raise HTTPException(status_code=NOT_FOUND)
    answer = await state.ava.call("POST", "/v1/email-code-reports", body=body.model_dump())
    return forwarded(answer)
