"""Who a web session's person is, looked up by user id (D73).

GET /v1/people/{user_id}/account   status, names, agreement, setup, chat and email

`GET /v1/people/telegram/{id}` answers for a Telegram sign-in. An email sign-in may be an
account with no Telegram (WhatsApp, or an email account from before D92), so the web asks by
user id instead. The answer has the same fields, plus where the person can be reached: their
Telegram id, their email as they typed it, whether a password is set, the email clause's
version (D92) and whether a chat is connected, which decides if the email may be removed.
"""

import uuid

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from ava.agreement.acceptance import has_accepted
from ava.api.account_models import AccountResponse
from ava.api.shared import state_of
from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus
from ava.people.setup import setup_state
from ava.people.username_service import username_need
from ava.signin.email_accounts import has_chat
from ava.signin.email_terms import NOTICE_VERSION as EMAIL_NOTICE_VERSION
from ava.signin.passwords import MIN_PASSWORD_LENGTH

router = APIRouter()


@router.get("/v1/people/{user_id}/account", response_model=AccountResponse)
async def account(request: Request, user_id: uuid.UUID) -> AccountResponse:
    state = state_of(request)
    async with state.engine.connect() as connection:
        row = (
            await connection.execute(
                select(
                    users.c.approval_status,
                    users.c.display_name,
                    users.c.username,
                    users.c.telegram_user_id,
                    users.c.frozen_at,
                    account_emails.c.email,
                    account_emails.c.password_hash,
                )
                .outerjoin(account_emails, account_emails.c.user_id == users.c.user_id)
                .where(users.c.user_id == user_id)
            )
        ).one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="no Ava user with that id")
        needs_agreement = not await has_accepted(connection, user_id)
        setup = await setup_state(connection, user_id)
        has_another_way_in = await has_chat(connection, user_id)
        need = await username_need(connection, user_id)
    return AccountResponse(
        user_id=user_id,
        status=ApprovalStatus(row.approval_status),
        display_name=row.display_name,
        username=row.username,
        telegram_user_id=None if row.telegram_user_id is None else int(row.telegram_user_id),
        email=row.email,
        has_password=row.password_hash is not None,
        password_min_length=MIN_PASSWORD_LENGTH,
        email_notice_version=EMAIL_NOTICE_VERSION,
        has_chat=has_another_way_in,
        needs_agreement=needs_agreement,
        needs_setup=setup["needs_setup"],
        chosen_language=setup["chosen_language"],
        is_frozen=row.frozen_at is not None,
        yosan_username=need.username,
        needs_username=need.is_needed,
    )
