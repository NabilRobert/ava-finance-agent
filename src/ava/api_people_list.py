"""Ava's route for the people the admin approved (src/ava/people_list.py).

GET /v1/admin/people   everyone approved, newest first

Both keys, as on every admin route (src/ava/api_people.py: admin_only).
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request

from ava.agreement import CURRENT_VERSION
from ava.api_people import admin_only
from ava.api_shared import state_of
from ava.people_list import approved_people

router = APIRouter(prefix="/v1/admin/people", dependencies=[Depends(admin_only)])


@router.get("")
async def people(
    request: Request, viewer_user_id: Annotated[uuid.UUID | None, Query()] = None
) -> dict[str, Any]:
    """`viewer_user_id`: the admin's own id, whose name may show to them. The newest
    agreement version comes along, so the page can show who still owes it."""
    async with state_of(request).engine.connect() as connection:
        people = await approved_people(connection, viewer_user_id)
    return {"people": people, "newest_version": CURRENT_VERSION}
