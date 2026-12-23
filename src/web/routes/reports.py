"""The web's report routes (D98): the person's "Laporkan / Usulkan" form, and the admin's
inbox, both forwarded to Yosan.

POST  /api/reports                       send one, from the page the person was on
GET   /api/admin/reports?kind=&status=&reference=   the inbox and the count of new ones
PATCH /api/admin/reports/{report_id}     the status and the private note
POST  /api/admin/reports/{report_id}/reply  one fixed reply, then the person is told

A sign-in code report (D97) arrives from the code email's own page (routes/code_report.py)
and is answered here, approved or rejected with the admin's reason, which the person reads.

The person's route adds their id from the session and the channel; the page sends only the
kind, the text and its path. A fixed reply reaches someone with Telegram here, through the
bot, as an entry fix does (web/routes/entry_fixes.py); someone whose only chat is WhatsApp
hears it with their next message (Yosan keeps it for them). While REPORTS_ON is off the
routes answer 404 before calling Yosan, which refuses on its own too.
"""

import uuid
from typing import Literal, TypedDict

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from bot.report_lines import reply_notice, report_lines_in
from web.routes.business import admin_headers
from web.sessions import Change, Person, admin_only
from web.state import WebState, forwarded, web_state

router = APIRouter()

NOT_FOUND = 404
ReportKindName = Literal["bug", "idea"]  # what a person sends from the web
ListedKindName = Literal["bug", "idea", "code"]  # what the inbox holds: code reports too (D97)
ReportStatusName = Literal["new", "seen", "done"]
ReplyKeyName = Literal[
    "fixed",
    "already_known",
    "works_as_intended",
    "planned",
    "not_planned",
    "need_detail",
    "approved",
    "rejected",
]


class ReportForm(BaseModel):
    """What the page sends: Yosan checks the text's length and the path's shape."""

    kind: ReportKindName
    text: str
    page: str | None = None  # the path the form was opened on; None if the page sent none


class ReportChange(BaseModel):
    """The admin's status and note; one left out stays as it is."""

    status: ReportStatusName | None = None
    note: str | None = None


class ReplyChoice(BaseModel):
    """The fixed reply, and on a code report the admin's reason; Yosan checks both."""

    reply: ReplyKeyName
    reason: str | None = None  # None: a reply with fixed words only


class ReplySentResponse(TypedDict):
    """The fields this route reads from Yosan's answer to a reply (ReplySentResponse in
    ava/api/report_models.py)."""

    reference: str  # names the report in the person's message
    kind: ListedKindName
    reply: ReplyKeyName
    reason: str | None  # None: a reply with fixed words only
    telegram_user_id: int | None  # None: no Telegram, so WhatsApp's queue tells them
    language: str | None  # None until they picked one


def _reports_on(state: WebState) -> None:
    if not state.settings.reports_on:
        raise HTTPException(status_code=NOT_FOUND)


@router.post("/api/reports")
async def send_report(request: Request, person: Change, form: ReportForm) -> JSONResponse:
    state = web_state(request)
    _reports_on(state)
    body = {**form.model_dump(mode="json", exclude_none=True), "channel": "web"}
    response = await state.ava.call("POST", f"/v1/people/{person.user_id}/reports", body=body)
    return forwarded(response)


@router.get("/api/admin/reports")
async def inbox(
    request: Request,
    person: Person,
    kind: ListedKindName | None = None,
    status: ReportStatusName | None = None,
    reference: str | None = None,  # as a person quoted it; Yosan reads "#3f2a6c" too
) -> JSONResponse:
    admin_only(person)
    state = web_state(request)
    _reports_on(state)
    chosen = (("kind", kind), ("status", status), ("reference", reference))
    params = {key: value for key, value in chosen if value}
    response = await state.ava.call(
        "GET", "/v1/admin/reports", params=params, extra_headers=admin_headers(state)
    )
    return forwarded(response)


@router.patch("/api/admin/reports/{report_id}")
async def change(
    request: Request, person: Change, report_id: uuid.UUID, body: ReportChange
) -> JSONResponse:
    admin_only(person)
    state = web_state(request)
    _reports_on(state)
    response = await state.ava.call(
        "PATCH",
        f"/v1/admin/reports/{report_id}",
        body=body.model_dump(mode="json", exclude_none=True),
        extra_headers=admin_headers(state),
    )
    if response.status_code == 204:
        return JSONResponse({"status": "changed"})
    return forwarded(response)


async def _tell_person(state: WebState, sent: ReplySentResponse) -> None:
    """The fixed reply on Telegram, in the person's own language; nothing here for someone
    without Telegram, whose reply waits in WhatsApp's queue, for a code report with nobody
    to tell, or for the admin's own report."""
    telegram_user_id = sent.get("telegram_user_id")
    if telegram_user_id is None or telegram_user_id == state.settings.admin_telegram_id:
        return
    lines = report_lines_in(sent.get("language"))
    await state.tell_person(
        int(telegram_user_id),
        reply_notice(lines, sent["reference"], sent["kind"], sent["reply"], sent.get("reason")),
    )


@router.post("/api/admin/reports/{report_id}/reply")
async def reply(
    request: Request, person: Change, report_id: uuid.UUID, body: ReplyChoice
) -> JSONResponse:
    admin_only(person)
    state = web_state(request)
    _reports_on(state)
    response = await state.ava.call(
        "POST",
        f"/v1/admin/reports/{report_id}/reply",
        body=body.model_dump(mode="json", exclude_none=True),
        extra_headers=admin_headers(state),
    )
    if response.is_success:
        await _tell_person(state, response.json())
    return forwarded(response)
