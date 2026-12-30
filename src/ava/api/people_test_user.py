"""Ava's routes for the admin's test users (src/ava/people/mark_test_user.py, D161).

POST   /v1/admin/people/{user_id}/test-user    Make them a test user: Yosan is free for them
DELETE /v1/admin/people/{user_id}/test-user    End it: they pay like anyone else

Beside the people list's other actions (people_list.py) and with their rules: both keys, never
the admin's own account, logged with the person's id only. The person is sent nothing; their
Paket page says it.
"""

import logging
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from ava.api.people import admin_only
from ava.api.people_list import AdminAction, refuse_own_account
from ava.api.shared import state_of
from ava.people.mark_test_user import end_test_user, make_test_user

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/admin/people", dependencies=[Depends(admin_only)])


class TestUserResponse(BaseModel):
    status: Literal["test_user", "ended"]


@router.post("/{user_id}/test-user", response_model=TestUserResponse)
async def start(
    request: Request, user_id: uuid.UUID, action: AdminAction | None = None
) -> TestUserResponse:
    refuse_own_account(user_id, None if action is None else action.actor_user_id)
    async with state_of(request).engine.begin() as connection:
        if not await make_test_user(connection, user_id):
            detail = "no approved person with that id, or already a test user"
            raise HTTPException(status_code=409, detail=detail)
    log.info("the admin made %s a test user", user_id)
    return TestUserResponse(status="test_user")


@router.delete("/{user_id}/test-user", response_model=TestUserResponse)
async def end(
    request: Request,
    user_id: uuid.UUID,
    actor_user_id: Annotated[uuid.UUID | None, Query()] = None,  # as AdminAction's
) -> TestUserResponse:
    refuse_own_account(user_id, actor_user_id)
    async with state_of(request).engine.begin() as connection:
        if not await end_test_user(connection, user_id):
            raise HTTPException(status_code=404, detail="no test user with that id")
    log.info("the admin ended %s's test user status", user_id)
    return TestUserResponse(status="ended")
