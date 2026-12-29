"""The first setup's route (D43).

PUT /v1/people/{user_id}/setup   keep the answers and mark the setup done; an empty body
                                 skips it, changing nothing else

The bot and the web call it with the caller key, like every route; the work is in
setup.py. Refused for someone waiting to be deleted, as the other settings are.
"""

import uuid
from datetime import UTC, datetime, time
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, field_validator

from ava.api.shared import state_of
from ava.offered_languages import OFFERED_LANGUAGES, is_offered
from ava.parsing.amount import Currency
from ava.people.setup import SetupChoices, TimeZoneCode, finish_setup
from ava.request.gates import is_pending_deletion

router = APIRouter()
NOT_FOUND = 404


class SetupBody(BaseModel):
    language: Literal["en", "id", "ja"] | None = None
    home_currency: Currency | None = None
    summary_at: time | None = None  # "21:30"; seconds are dropped
    is_summary_enabled: bool | None = None
    time_zone: TimeZoneCode | None = None

    @field_validator("language")
    @classmethod
    def _offered(cls, language: str | None) -> str | None:
        """Only an offered language may be chosen (D154); the Literal keeps all three."""
        if language is not None and not is_offered(language):
            message = (
                f"{language!r} isn't offered now: choose one of {', '.join(OFFERED_LANGUAGES)}"
            )
            raise ValueError(message)
        return language


@router.put("/v1/people/{user_id}/setup")
async def save_setup(request: Request, user_id: uuid.UUID, body: SetupBody) -> dict[str, str]:
    state = state_of(request)
    choices = SetupChoices(
        body.language, body.home_currency, body.summary_at, body.is_summary_enabled, body.time_zone
    )
    async with state.engine.begin() as connection:
        if await is_pending_deletion(connection, user_id):
            raise HTTPException(status_code=NOT_FOUND, detail="no Ava user with this id")
        if not await finish_setup(connection, user_id, choices, datetime.now(UTC)):
            raise HTTPException(status_code=NOT_FOUND, detail="no Ava user with this id")
    return {"status": "set_up"}
