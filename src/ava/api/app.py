"""Ava's HTTP API: the one back end its front ends call (D19).

    POST   /v1/questions                           ask; the answer streams as JSON lines
                                                   (with a `channel`, in the Ask thread, D37)

Deleting an owner is in api/deletions.py, and the person for a Telegram account in
api/people_telegram.py. The entries' routes are in api/entries.py, attaching, opening and
deleting receipts in api/receipts.py, businesses and approvals in api/people.py, and the
admin's activity dashboard in api/activity.py, the Ask conversation's thread in
api/chat.py, the user agreement in api/agreement.py, and a person's home currency in
api/currency.py, and reports and the admin's inbox of them in api/reports.py.

The callers are Ava's own front ends, the Telegram bot and the web back end
(D19, D22). The caller's key travels in `X-Caller-Key` and the idempotency key in
`Idempotency-Key` (G1). A missing key is a recorded refusal, not a
validation error, so refusals can be counted by reason.
"""

import json
import logging
import uuid
from collections.abc import AsyncGenerator
from contextlib import aclosing, asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.api.account import router as account_router
from ava.api.account_email import router as account_email_router
from ava.api.activity import router as activity_router
from ava.api.agreement import router as agreement_router
from ava.api.announcement_chats import router as announcement_chats_router
from ava.api.announcements import router as announcements_router
from ava.api.assets import router as assets_router
from ava.api.bell import router as bell_router
from ava.api.categories import router as categories_router
from ava.api.chat import kept_answer, recall_for
from ava.api.chat import router as chat_router
from ava.api.chat_connect import router as chat_connect_router
from ava.api.code_reports import router as code_reports_router
from ava.api.contact_number import router as contact_number_router
from ava.api.currency import router as currency_router
from ava.api.deletion_day import router as deletion_day_router
from ava.api.deletions import router as deletions_router
from ava.api.draft_as_debt import router as draft_as_debt_router
from ava.api.email import router as email_router
from ava.api.email_signup import router as email_signup_router
from ava.api.entries import router as entries_router
from ava.api.entry_fixes import router as entry_fixes_router
from ava.api.entry_totals import router as entry_totals_router
from ava.api.exports import router as exports_router
from ava.api.feedback import router as feedback_router
from ava.api.free_month_list import router as free_month_list_router
from ava.api.health import router as health_router
from ava.api.holding_deletion import router as holding_deletion_router
from ava.api.holding_edits import router as holding_edits_router
from ava.api.holding_kinds import router as holding_kinds_router
from ava.api.holdings import router as holdings_router
from ava.api.languages import router as languages_router
from ava.api.own_payments import router as own_payments_router
from ava.api.payments import router as payments_router
from ava.api.payments_admin import router as payments_admin_router
from ava.api.payments_income import router as payments_income_router
from ava.api.people import admin_router
from ava.api.people import router as people_router
from ava.api.people_list import router as people_list_router
from ava.api.people_telegram import router as people_telegram_router
from ava.api.people_test_user import router as people_test_user_router
from ava.api.plan import router as plan_router
from ava.api.plan_question_counts import router as plan_question_counts_router
from ava.api.plan_reminders import router as plan_reminders_router
from ava.api.problems import answer_problems
from ava.api.receipts import router as receipts_router
from ava.api.reports import admin_router as report_inbox_router
from ava.api.reports import reports_setup
from ava.api.reports import router as reports_router
from ava.api.saved_entries import router as saved_entries_router
from ava.api.setup import router as setup_router
from ava.api.shared import (
    AvaState,
    CallerKey,
    IdempotencyKey,
    Operator,
    caller_only,
    result_response,
    state_of,
)
from ava.api.sheet import router as sheet_router
from ava.api.sheet_entries import router as sheet_entries_router
from ava.api.sheet_manage import router as sheet_manage_router
from ava.api.signin import router as signin_router
from ava.api.summaries import router as summaries_router
from ava.api.terms_notice import router as terms_notice_router
from ava.api.username_notices import router as username_notices_router
from ava.api.usernames import router as usernames_router
from ava.api.whatsapp import router as whatsapp_router
from ava.api.whatsapp_not_me import router as whatsapp_not_me_router
from ava.api.whatsapp_notices import router as whatsapp_notices_router
from ava.api.whatsapp_rekey import router as whatsapp_rekey_router
from ava.ask.answer import AskServices, Question, answer_stream, prepare
from ava.ask.chat import Thread
from ava.ask.judge import finish_judging
from ava.ask.models import build_ask_services
from ava.ask.record import ErrorEvent
from ava.content.chat_tables import ChatChannel
from ava.database.engines import make_engine
from ava.entries.attach import AttachKeys
from ava.entries.file_store import FileStore
from ava.limits.upload_limit import refuse_oversized_uploads
from ava.offered_languages import switch_japanese
from ava.payments.setup import payments_setup
from ava.plans.reminder_loop import reminders_running
from ava.request.channel import note_channel
from ava.request.gates import Admission
from ava.request.request_fields import QuestionFields
from ava.request.sensitive_names import answer_sensitive_names
from ava.settings import AvaSettings
from ava.sheet.queue import queue_running
from ava.sheet.services import sheet_services
from ava.signin.resend_sender import sender_from
from ava.signin.web_sessions import refuse_ended_sessions
from ava.telemetry import FASTAPI_OWN_TELEMETRY_OFF, database_check, heartbeat, instrument_app

router = APIRouter()
log = logging.getLogger(__name__)


class QuestionBody(QuestionFields):
    user_id: uuid.UUID
    channel: ChatChannel | None = None  # where the person asked; None: one-shot, not kept


@router.post("/v1/questions", response_model=None)
async def ask_question(
    request: Request,
    body: QuestionBody,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse | StreamingResponse:
    state = state_of(request)
    admission = Admission(caller_key, idempotency_key, body.user_id, body.business_id)
    thread = Thread(body.user_id, body.business_id)
    recall = recall_for(state, thread) if body.channel else None
    question = Question(admission, body.question, recall)
    prepared = await prepare(state.engine, question, state.services)
    if isinstance(prepared, dict):
        return result_response(prepared)
    events = answer_stream(state.engine, prepared, state.services, body.question)
    if body.channel:
        events = kept_answer(events, state, thread, body.channel, body.question)

    async def json_lines() -> AsyncGenerator[str]:
        try:
            # Closed here, in this task, however the loop ends (bug 83, ask/model_run.py).
            async with aclosing(events):
                async for event in events:
                    yield json.dumps(event, default=str) + "\n"
        except Exception as error:
            # A database error mid-answer: say so rather than cut the stream off. The request
            # row it couldn't close is closed by the nightly purge (retention.py). Only the
            # error's type is logged: its text can hold the person's data.
            log.warning("an answer's stream broke: %s", type(error).__name__)
            request_id = str(prepared.deps.recorder.request_id)
            failure: ErrorEvent = {"type": "error", "request_id": request_id}
            yield json.dumps(failure) + "\n"

    return StreamingResponse(json_lines(), media_type="application/x-ndjson")


ROUTERS = (
    router,
    languages_router,
    deletion_day_router,
    deletions_router,
    people_telegram_router,
    entries_router,
    draft_as_debt_router,
    entry_totals_router,
    saved_entries_router,
    categories_router,
    receipts_router,
    exports_router,
    people_router,
    plan_router,
    plan_reminders_router,
    plan_question_counts_router,
    usernames_router,
    contact_number_router,
    username_notices_router,
    people_list_router,
    people_test_user_router,
    free_month_list_router,
    admin_router,
    activity_router,
    entry_fixes_router,
    signin_router,
    email_router,
    code_reports_router,
    email_signup_router,
    account_email_router,
    account_router,
    chat_connect_router,
    chat_router,
    agreement_router,
    currency_router,
    summaries_router,
    terms_notice_router,
    setup_router,
    feedback_router,
    assets_router,
    holdings_router,
    holding_deletion_router,
    holding_kinds_router,
    holding_edits_router,  # after deletion and kinds: neither is a holding id
    sheet_router,
    sheet_manage_router,
    sheet_entries_router,
    whatsapp_router,
    whatsapp_notices_router,
    whatsapp_not_me_router,
    whatsapp_rekey_router,
    reports_router,
    report_inbox_router,
    payments_router,
    own_payments_router,
    payments_admin_router,
    payments_income_router,
    bell_router,
    announcements_router,
    announcement_chats_router,
)


def create_app(
    settings: AvaSettings,
    engine: AsyncEngine | None = None,
    ask_services: AskServices | None = None,
) -> FastAPI:
    """The app. Tests pass their own engine and model; otherwise both come from settings."""
    switch_japanese(settings.japanese_on)  # D154: only Ava reads the setting
    keys = AttachKeys(
        settings.require(settings.caller_key, "AVA_CALLER_KEY"), settings.master_key_bytes()
    )
    services = ask_services or build_ask_services(settings, keys.caller_key)
    own_engine = engine is None
    database = engine or make_engine(
        settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL")
    )

    sheet = sheet_services(settings)
    email_sender = sender_from(settings)  # None until Resend's key and address are set (D86)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        # A heartbeat span every 15 minutes while Ava's database answers (ava/telemetry.py),
        # the Google Sheet's write queue when a key is set (D62), and the plan reminders
        # once plans have a start day (D137).
        async with (
            heartbeat(database_check(database)),
            queue_running(database, sheet),
            reminders_running(
                database,
                settings.plans_start_on,
                email_sender,
                is_deletion_on=settings.unpaid_deletion_on,
            ),
        ):
            yield
        await finish_judging()  # judgements still running need the database (D33)
        if own_engine:
            await database.dispose()

    # FastAPI's own tracing records paths with ids in them; TracingMiddleware records routes.
    app = FastAPI(title="Ava", lifespan=lifespan, telemetry=FASTAPI_OWN_TELEMETRY_OFF)
    instrument_app(app)
    app.state.ava = AvaState(
        database,
        keys,
        FileStore(settings.files_dir),
        services,
        settings.admin_key,
        Operator(settings.operator_name, settings.operator_contact),
        sheet,
        whatsapp_number=settings.whatsapp_number,
        email_sender=email_sender,
        is_web_signup_on=settings.web_signup_on,
        reports=reports_setup(settings),
        web_url=settings.web_url,
        payments=payments_setup(settings),
    )
    app.middleware("http")(refuse_oversized_uploads("/v1/attachments"))
    app.middleware("http")(refuse_oversized_uploads("/v1/people/[^/]+/plan-request/proofs"))
    app.middleware("http")(refuse_ended_sessions(database))
    app.middleware("http")(note_channel)
    # Every router behind the caller's key, so a new route fails closed; /health alone is
    # open, for compose's healthcheck.
    for each in ROUTERS:
        app.include_router(each, dependencies=[Depends(caller_only)])
    app.include_router(health_router)
    answer_problems(app)
    answer_sensitive_names(app)
    return app
