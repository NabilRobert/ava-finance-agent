"""Ava's routes for the person behind a Telegram account (D21, D23, D35).

    POST   /v1/people/telegram                     the user for a Telegram account (D21)
    GET    /v1/people/telegram/{telegram_user_id}  the same, without registering anyone

app.py puts this router behind the caller's key with the others, before api/people.py's,
so these paths are matched first as they always were.
"""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Request
from pydantic import BaseModel, Field

from ava.agreement.acceptance import has_accepted
from ava.agreement.registration import Acceptance, StaleAgreementError, person_with_agreement
from ava.api.agreement import stale_agreement
from ava.api.people_models import FoundPersonResponse, TelegramPersonResponse
from ava.api.shared import state_of
from ava.metadata.vocabulary import AgreementChannel
from ava.people.approvals import TelegramPerson, find_telegram_user
from ava.people.freezing import is_frozen
from ava.people.setup import setup_state
from ava.people.username_service import username_need
from ava.request.fields import BIGINT_MAX, PersonName, TelegramUserId, Username

router = APIRouter()


class TelegramPersonBody(BaseModel):
    telegram_user_id: TelegramUserId
    display_name: PersonName
    username: Username | None = None
    # Set when the person has just tapped Accept on this version of the agreement (D35).
    accepted_version: int | None = Field(default=None, gt=0)
    channel: AgreementChannel = AgreementChannel.BOT
    # Telegram's language for the person, kept for messages sent at night (D42).
    language: Literal["en", "id", "ja"] | None = None


@router.post(
    "/v1/people/telegram",
    response_model=TelegramPersonResponse,
    # Someone blocked or not yet registered gets no setup fields, as before.
    response_model_exclude_unset=True,
)
async def person_for_telegram(request: Request, body: TelegramPersonBody) -> TelegramPersonResponse:
    """Registered only with an acceptance (D35); pending until Arthur approves (D23).

    `is_new` tells the front end to notify him.
    """
    state = state_of(request)
    person = TelegramPerson(body.telegram_user_id, body.display_name, body.username, body.language)
    acceptance = (
        None if body.accepted_version is None else Acceptance(body.accepted_version, body.channel)
    )
    try:
        async with state.engine.begin() as connection:
            now, key = datetime.now(UTC), state.keys.master_key
            found = await person_with_agreement(connection, person, acceptance, now, key)
    except StaleAgreementError:
        raise stale_agreement() from None
    return TelegramPersonResponse.model_validate(found)


@router.get("/v1/people/telegram/{telegram_user_id}")
async def find_person(
    request: Request,
    telegram_user_id: Annotated[int, Path(gt=0, le=BIGINT_MAX)],
) -> FoundPersonResponse:
    """For the web, which asks on every visit whether its signed-in person is let in yet."""
    state = state_of(request)
    async with state.engine.connect() as connection:
        found = await find_telegram_user(connection, telegram_user_id)
        if found is None:
            raise HTTPException(status_code=404, detail="no Ava user for this Telegram account")
        needs_agreement = not await has_accepted(connection, found.user_id)
        setup = await setup_state(connection, found.user_id)
        frozen = await is_frozen(connection, found.user_id)
        need = await username_need(connection, found.user_id)
    return FoundPersonResponse(
        user_id=str(found.user_id),
        status=found.status.value,
        display_name=found.display_name,
        username=found.username,
        needs_agreement=needs_agreement,
        needs_setup=setup["needs_setup"],
        chosen_language=setup["chosen_language"],
        is_frozen=frozen,
        yosan_username=need.username,
        needs_username=need.is_needed,
    )
