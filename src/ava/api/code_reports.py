"""Reporting a sign-in code nobody asked for (D97). The web back end calls it from the page
the email's "Report it" link opens; people never call it.

POST /v1/email-code-reports   use a report token: the inbox's codes pause for a day

The answer is the same for every token. `paused_until` tells the web back end whether to
alert the admin, and the web never passes it on: the page says the same thanks to a used,
expired or made-up token, so it reveals nothing (`signin/code_reports.py`).

`code_email` is how both code sends (sign-in, and Account's add-email) get their report
token: one is saved for each email that goes, just before it goes.
"""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from ava.api.shared import AvaState, state_of
from ava.signin.code_reports import MAX_REPORT_TOKEN_LENGTH, report_code, save_report_token
from ava.signin.email_address import email_key
from ava.signin.email_codes import email_code_key
from ava.signin.email_sender import CodeEmail

router = APIRouter()


class CodeReportBody(BaseModel):
    """The token from a report link, as the page read it after the #."""

    token: str = Field(max_length=MAX_REPORT_TOKEN_LENGTH)


class CodeReportResponse(BaseModel):
    """A report was taken, whatever the token was; only the web back end reads the rest."""

    status: Literal["reported"] = "reported"
    paused_until: datetime | None  # None when the token did nothing: used, expired or made up


async def code_email(
    state: AvaState, address: str, code: str, minutes: int, language: str
) -> CodeEmail:
    """The code email for `address`, with a new report token saved for it."""
    key = email_code_key(state.keys.master_key)
    async with state.engine.begin() as connection:
        token = await save_report_token(connection, key, email_key(address), datetime.now(UTC))
    return CodeEmail(address, code, minutes, language, token)


@router.post("/v1/email-code-reports", response_model=CodeReportResponse)
async def report_email_code(request: Request, body: CodeReportBody) -> CodeReportResponse:
    state = state_of(request)
    key = email_code_key(state.keys.master_key)
    async with state.engine.begin() as connection:
        paused_until = await report_code(connection, key, body.token, datetime.now(UTC))
    return CodeReportResponse(paused_until=paused_until)
