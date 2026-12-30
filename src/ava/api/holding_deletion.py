"""Deleting a person's holdings over the API (D57), for the bot's five steps.

GET    /v1/people/{user_id}/holdings/deletion   what would go (count, since) and any deadline
POST   /v1/people/{user_id}/holdings/deletion   switch assets off and delete in 3 days; the
                                                body's `channel` (bot when left out) is kept
DELETE /v1/people/{user_id}/holdings/deletion   Undo, until the owner job has run
GET    /v1/holdings/deletion-reminders          who to remind the day before (the bot asks)
POST   /v1/holdings/deletion-reminders/{user_id} that one was reminded

The deletion itself is the owner job's (`ava purge-deletions`): only the owner's login
deletes, within the cap of 2 a day (src/ava/holdings/deletion.py).
"""

import uuid
from datetime import UTC, date, datetime
from typing import Self

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.holding_models import StatusResponse
from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.content.asset_tables import feature_choices
from ava.deletion.owners import GRACE_PERIOD
from ava.holdings.deletion import (
    DueReminder,
    cancel_deletion,
    due_reminders,
    mark_reminded,
    pending_until,
    request_deletion,
    what_goes,
)
from ava.metadata.vocabulary import AgreementChannel, Feature
from ava.notices.assets import NOTICE_VERSION
from ava.request.gates import Admission
from ava.request.owners import person_zone
from ava.sheet.stopped import write_stopped_line
from ava.sheet.switch_off import switch_sheet_off_with_assets

router = APIRouter()


class HoldingDeletionResponse(BaseModel):
    """GET /v1/people/{id}/holdings/deletion: what deleting would take, and any deadline."""

    count: int
    since: date | None  # when the first was added; None with no holdings
    delete_after: str | None  # a deletion asked: when it runs (ISO time); None otherwise
    would_delete_on: date  # if asked now, the day it would happen where the person is


class DeletionAskedResponse(BaseModel):
    """POST /v1/people/{id}/holdings/deletion: assets are off; the holdings go after this."""

    delete_after: str  # ISO time in UTC
    delete_on: date  # the same moment's day where the person is


class DeletionUndoneResponse(BaseModel):
    """DELETE /v1/people/{id}/holdings/deletion."""

    cancelled: bool  # False: there was none waiting, or the owner job already ran


class DeletionReminderResponse(BaseModel):
    """One person to remind, the day before their holdings are deleted."""

    user_id: str
    telegram_user_id: int
    language: str | None  # Telegram's language for them; None when it never said
    delete_on: date  # on their own clock

    @classmethod
    def of(cls, reminder: DueReminder) -> Self:
        return cls(
            user_id=str(reminder.user_id),
            telegram_user_id=reminder.telegram_user_id,
            language=reminder.language,
            delete_on=reminder.delete_on,
        )


class DeletionBody(BaseModel):
    """Where the person asked: the switch-off row records it. The bot sends no body."""

    channel: AgreementChannel = AgreementChannel.BOT


def _when(moment: datetime | None) -> str | None:
    return None if moment is None else moment.astimezone(UTC).isoformat()


async def _day_of(connection: AsyncConnection, user_id: uuid.UUID, moment: datetime) -> date:
    """The day `moment` falls on where the person is: the date they are shown."""
    return moment.astimezone(await person_zone(connection, user_id)).date()


@router.get("/v1/people/{user_id}/holdings/deletion", response_model=HoldingDeletionResponse)
async def read_deletion(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> HoldingDeletionResponse | JSONResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "read",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        goes = await what_goes(connection, user_id)
        deadline = await pending_until(connection, user_id)
        would_delete_on = await _day_of(connection, user_id, datetime.now(UTC) + GRACE_PERIOD)
    return HoldingDeletionResponse(
        count=goes.count,
        since=goes.since,
        delete_after=_when(deadline),
        would_delete_on=would_delete_on,  # if asked now: the explanation's date (step 1)
    )


@router.post("/v1/people/{user_id}/holdings/deletion", response_model=DeletionAskedResponse)
async def ask_deletion(
    request: Request,
    user_id: uuid.UUID,
    body: DeletionBody | None = None,
    caller_key: CallerKey = None,
) -> DeletionAskedResponse | JSONResponse:
    """After the typed word (step 3): assets go off at once, the holdings in 3 days."""
    state = state_of(request)
    now = datetime.now(UTC)
    channel = (body or DeletionBody()).channel
    async with state.engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "correct",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        # The sheet needs assets on, so it goes off with them (design, section 4).
        stopped = await switch_sheet_off_with_assets(connection, state.sheet, user_id, channel)
        await connection.execute(
            feature_choices.insert().values(
                choice_id=uuid.uuid4(),
                user_id=user_id,
                feature=Feature.ASSETS,
                is_on=False,
                notice_version=NOTICE_VERSION,
                channel=channel,
                chosen_at=now,
            )
        )
        deadline = await request_deletion(connection, user_id, now)
        delete_on = await _day_of(connection, user_id, deadline)
    if state.sheet is not None and stopped is not None:
        await write_stopped_line(state.sheet.sheets, stopped, now)
    delete_after = deadline.astimezone(UTC).isoformat()
    return DeletionAskedResponse(delete_after=delete_after, delete_on=delete_on)


@router.delete("/v1/people/{user_id}/holdings/deletion", response_model=DeletionUndoneResponse)
async def undo_deletion(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> DeletionUndoneResponse | JSONResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "correct",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        cancelled = await cancel_deletion(connection, user_id)
    return DeletionUndoneResponse(cancelled=cancelled)


@router.get("/v1/holdings/deletion-reminders")
async def reminders(request: Request) -> list[DeletionReminderResponse]:
    async with state_of(request).engine.connect() as connection:
        due = await due_reminders(connection, datetime.now(UTC))
    return [DeletionReminderResponse.of(reminder) for reminder in due]


@router.post("/v1/holdings/deletion-reminders/{user_id}")
async def reminded(request: Request, user_id: uuid.UUID) -> StatusResponse:
    async with state_of(request).engine.begin() as connection:
        await mark_reminded(connection, user_id, datetime.now(UTC))
    return StatusResponse(status="reminded")
