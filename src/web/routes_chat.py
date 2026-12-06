"""The web's Ask thread routes (D37): Ava's, for the signed-in person.

GET  /api/chat           the person's thread in this scope (the newest exchanges, or only
                         those after `after`; the Ask page asks every few seconds)
POST /api/chat/topics    "Topik baru": Ava's memory of the thread starts afresh

Questions and messages typed in Ask join the thread through /api/questions and
/api/entries/drafts (routes_entries.py), which tell Ava they came from the web.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ava_client import owned_body
from web.routes_entries import BusinessId, business_text
from web.sessions import Change, Person
from web.state import forwarded, web_state

router = APIRouter()


class TopicBody(BaseModel):
    business_id: uuid.UUID | None = None


@router.get("/api/chat")
async def read_chat(
    request: Request,
    person: Person,
    business_id: BusinessId = None,
    after: Annotated[uuid.UUID | None, Query()] = None,
) -> JSONResponse:
    params = owned_body(person.user_id, business_text(business_id))
    if after is not None:
        params["after"] = str(after)
    return forwarded(await web_state(request).ava.call("GET", "/v1/chat", params=params))


@router.post("/api/chat/topics")
async def start_topic(request: Request, person: Change, body: TopicBody) -> JSONResponse:
    ava_body = owned_body(person.user_id, business_text(body.business_id), channel="web")
    return forwarded(await web_state(request).ava.call("POST", "/v1/chat/topics", body=ava_body))
