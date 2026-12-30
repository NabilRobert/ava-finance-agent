"""Ava's routes for the Ask conversation (D37), and what the other routes call to keep it.

GET  /v1/chat           a person's thread in one scope: the newest exchanges, or only those
                        after a given message (the web asks every few seconds)
POST /v1/chat/topics    "Topik baru" (`/new` on Telegram): Ava's memory starts afresh
GET  /v1/chat/drafts/{draft_id}   what became of a draft: saved or turned down on any
                        channel, or neither yet (D116); a read that changes nothing

A question or a message sent with a `channel` (the bot's and the web's Ask) is part of
the thread: the question route remembers the thread before answering and keeps the
exchange once Ava has answered; the draft route keeps an entry exchange, and confirming
or turning down the draft records its outcome. Without a channel (the offline suite, the
web's entry form) a request stays one-shot and writes nothing here.
"""

import uuid
from collections.abc import AsyncGenerator
from contextlib import aclosing
from datetime import UTC, datetime
from functools import partial
from typing import Annotated, Literal, NotRequired, TypedDict

from fastapi import APIRouter, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ava.api.draft_models import DraftOutcomeResponse
from ava.api.question_models import ChatResponse, TopicResponse
from ava.api.shared import AvaState, CallerKey, plans_start_of, refusal_of, state_of
from ava.ask.answer import Recall
from ava.ask.chat import (
    Exchange,
    ExchangeBody,
    OutcomeEntry,
    Saved,
    Thread,
    draft_outcome,
    keep_exchange,
    mark_draft,
    scope_to_thread,
)
from ava.ask.chat_memory import remembered_turns
from ava.ask.chat_read import read_thread
from ava.ask.record import AnswerEvent
from ava.content.chat_tables import ChatChannel, ChatKind, DraftOutcome
from ava.request.gates import Admission
from ava.request.sensitive_names import SENSITIVE_NUMBER

# The draft route's answers that are entries, kept in the thread: a draft, or the note
# saying why there is none. "not_an_entry" goes on to be asked as a question instead. A
# bare amount's question and its cancelling (D112) are kept too, so a reload or a second
# tab still shows what the next message will name.
ENTRY_STATUSES = frozenset(
    {"draft", "choose_amount", SENSITIVE_NUMBER, "unreadable", "needs_name", "name_cancelled"}
)
DRAFT_STATUSES = frozenset({"draft", "choose_amount"})

router = APIRouter()


class ThreadQuery(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    after: uuid.UUID | None = None


class ScopeQuery(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None


class TopicBody(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    channel: ChatChannel


class GoneDraft(TypedDict):
    """The answer for a draft that's no longer waiting, and what became of it if known."""

    status: Literal["draft_not_found"]
    outcome: NotRequired[str]  # saved or discarded, when the thread saw it
    entry: NotRequired[OutcomeEntry]  # saved, while the entry still exists


@router.get("/v1/chat", response_model=ChatResponse)
async def read_chat(
    request: Request, query: Annotated[ThreadQuery, Query()], caller_key: CallerKey = None
) -> ChatResponse | JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, None, query.user_id, query.business_id)
    thread = Thread(query.user_id, query.business_id)
    # A transaction, not a plain read: opening the thread may make the person's data key.
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, admission, "read", starts_on=plans_start_of(request))
        if refusal is not None:
            return refusal
        messages = await read_thread(connection, state.keys.master_key, thread, query.after)
    # Encoded as FastAPI always encoded this answer, so the receipts' times keep "+00:00".
    return ChatResponse.model_validate(jsonable_encoder({"messages": messages}))


@router.get("/v1/chat/drafts/{draft_id}", response_model=DraftOutcomeResponse)
async def read_draft_outcome(
    request: Request,
    draft_id: uuid.UUID,
    query: Annotated[ScopeQuery, Query()],
    caller_key: CallerKey = None,
) -> DraftOutcomeResponse | JSONResponse:
    """Whether a draft was saved or turned down, wherever that happened, so WhatsApp only
    calls one unsaved when it is (D116). Only the person's own thread is looked in, so
    someone else's draft id reads as None, like a draft still waiting."""
    state = state_of(request)
    admission = Admission(caller_key, None, query.user_id, query.business_id)
    async with state.engine.connect() as connection:
        refusal = await refusal_of(connection, admission, "read", starts_on=plans_start_of(request))
        if refusal is not None:
            return refusal
        thread = Thread(query.user_id, query.business_id)
        outcome = await draft_outcome(connection, thread, draft_id)
    return DraftOutcomeResponse.model_validate({"outcome": outcome and outcome["outcome"]})


@router.post("/v1/chat/topics", response_model=TopicResponse)
async def start_topic(
    request: Request, body: TopicBody, caller_key: CallerKey = None
) -> TopicResponse | JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, None, body.user_id, body.business_id)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(
            connection, admission, "record", starts_on=plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        marker = Exchange(ChatKind.TOPIC, body.channel)
        thread = Thread(body.user_id, body.business_id)
        await keep_exchange(connection, state.keys.master_key, thread, marker, datetime.now(UTC))
    return TopicResponse(status="started")


def recall_for(state: AvaState, thread: Thread) -> Recall:
    """How the question route remembers the thread, once the gates have let the person in."""
    return partial(remembered_turns, master_key=state.keys.master_key, thread=thread)


async def _keep(state: AvaState, thread: Thread, exchange: Exchange) -> None:
    async with state.engine.begin() as connection:
        await keep_exchange(connection, state.keys.master_key, thread, exchange, datetime.now(UTC))


async def kept_answer(
    events: AsyncGenerator[AnswerEvent],
    state: AvaState,
    thread: Thread,
    channel: ChatChannel,
    question: str,
) -> AsyncGenerator[AnswerEvent]:
    """Passes the answer's events on, keeping the exchange just before the final event.

    Only an answer is kept, with any grounding warning, as the person saw it; a failed or
    abandoned answer leaves nothing in the thread.
    """
    shown: list[str] = []
    async with aclosing(events):  # closed in this task, never left to asyncio (bug 83)
        async for event in events:
            if event["type"] == "text":
                shown.append(event["text"])
            if event["type"] == "done":
                # The kind text is kept once, as shown; the flag itself never is (bug 251).
                answer = event["answer"] if event.get("is_kind_text") else "".join(shown)
                body: ExchangeBody = {
                    "text": question,
                    "answer": answer,
                    "entry_count": event.get("entry_count", 0),
                }
                request_id = uuid.UUID(event["request_id"])
                await _keep(state, thread, Exchange(ChatKind.QUESTION, channel, body, request_id))
            yield event


async def keep_draft_exchange(
    state: AvaState,
    thread: Thread,
    channel: ChatChannel | None,
    text: str,
    result: dict[str, object],
) -> None:
    """Keeps a message that was read as an entry, with its draft or the note saying why not.

    A message refused for a card or account number is kept without its words, only the
    refusal: the number is never stored (drafts.py), and the thread still shows, here and on
    the other channels, that a message was sent and why nothing came of it."""
    status = result.get("status")
    if channel is None or status not in ENTRY_STATUSES:
        return
    is_draft = status in DRAFT_STATUSES
    body: ExchangeBody = {"reply": result}
    if status != SENSITIVE_NUMBER:
        body["text"] = text
    exchange = Exchange(
        ChatKind.ENTRY,
        channel,
        body,
        request_id=uuid.UUID(str(result["request_id"])),
        draft_id=uuid.UUID(str(result["draft_id"])) if is_draft else None,
        outcome=DraftOutcome.PENDING if is_draft else None,
    )
    await _keep(state, thread, exchange)


async def gone_draft(state: AvaState, thread: Thread, draft_id: uuid.UUID) -> GoneDraft:
    """The answer for a draft that's no longer waiting, saying what became of it if the thread
    knows: saved or turned down already, perhaps on the other channel."""
    async with state.engine.connect() as connection:
        outcome = await draft_outcome(connection, thread, draft_id)
    gone: GoneDraft = {"status": "draft_not_found"}
    if outcome is not None:
        gone["outcome"] = outcome["outcome"]
        if "entry" in outcome:
            gone["entry"] = outcome["entry"]
    return gone


async def record_saved_draft(
    state: AvaState, thread: Thread, draft_id: uuid.UUID, result: dict[str, object]
) -> None:
    """A draft in the thread was saved: its exchange now points at the entry."""
    if result.get("status") != "saved":
        return
    entry_id = uuid.UUID(str(result["entry_id"]))
    saved_by = uuid.UUID(str(result["request_id"])) if result.get("request_id") else None
    async with state.engine.begin() as connection:
        await scope_to_thread(connection, thread)
        saved = Saved(entry_id, saved_by)
        await mark_draft(connection, thread.user_id, draft_id, DraftOutcome.SAVED, saved)
