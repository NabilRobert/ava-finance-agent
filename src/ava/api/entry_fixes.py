"""Ava's route for the admin fixing someone's saved entry (D33 addendum, agreement v4).

PATCH /v1/admin/entries/{entry_id}   fix the entry a Proses Yosan story ended in

Both keys, as on every admin route (src/ava/api/people.py: admin_only). The work and
its record are in src/ava/entries/fixes.py.
"""

import uuid
from datetime import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.api.ledger_models import EntryFixedResponse
from ava.api.people import admin_only
from ava.api.saved_entries import ENTRY_PROBLEM_STATUS
from ava.api.shared import refused_read, state_of
from ava.entries.changes import EntryChanges, EntryProblemError
from ava.entries.fixes import EntryFix, fix_entry
from ava.request.fields import BoundedDay
from ava.request.gates import RefusedError
from ava.request.request_fields import MAX_ENTRY_RUPIAH, CategoryName, EntryName

router = APIRouter(prefix="/v1/admin/entries", dependencies=[Depends(admin_only)])


class EntryFixBody(BaseModel):
    """Only the fields Yosan reads from a message; each one left out stays as it is."""

    admin_user_id: uuid.UUID  # from the web back end's session
    request_id: uuid.UUID  # the story the entry came from: it says whose entry this is
    transaction_name: EntryName | None = None
    amount_minor: int | None = Field(default=None, gt=0, le=MAX_ENTRY_RUPIAH)
    category: CategoryName | None = None
    occurred_on: BoundedDay | None = None
    occurred_time: time | None = None


@router.patch("/{entry_id}", response_model=EntryFixedResponse)
async def fix_saved(
    request: Request, entry_id: uuid.UUID, body: EntryFixBody
) -> EntryFixedResponse | JSONResponse:
    changes = EntryChanges(
        transaction_name=body.transaction_name,
        amount_minor=body.amount_minor,
        occurred_on=body.occurred_on,
        category=body.category,
        occurred_time=body.occurred_time,
    )
    fix = EntryFix(body.admin_user_id, body.request_id, entry_id, changes)
    async with state_of(request).engine.begin() as connection:
        try:
            return await fix_entry(connection, fix)
        except RefusedError as refusal:
            return refused_read(refusal)
        except EntryProblemError as problem:
            status = ENTRY_PROBLEM_STATUS[problem.status]
            return JSONResponse({"status": problem.status}, status_code=status)
