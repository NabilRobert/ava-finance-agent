"""How an answered question is written down (A7): the grounding check, the final event, and
the request's last row with its steps, grades, spend, kept result and cached answer.

Split from ask/answer.py, which prepares the question and streams the model's words; this is what
happens once the words are in (or a kept answer is sent).
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal, TypedDict

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.ask.answer_cache import CachedAnswer, keep_answer
from ava.ask.graders import Grade, Pulled, grade_answer
from ava.ask.grounding import check_grounding, ungrounded_warning
from ava.content.tables import idempotency_keys
from ava.database.owner_scope import scope_to
from ava.limits.budget import add_spend
from ava.metadata.vocabulary import ErrorType, RequestStatus, StepKind
from ava.metadata.writer import record_grades
from ava.request.recording import StepFailedError

if TYPE_CHECKING:
    from ava.ask.answer import PreparedAsk


class TextEvent(TypedDict):
    """A piece of the answer's text as it streams, or the warning edited in after it."""

    type: Literal["text"]
    text: str


class ErrorEvent(TypedDict):
    """The answer failed: the model timed out or broke, or the stream did."""

    type: Literal["error"]
    request_id: str


class DoneEvent(CachedAnswer):
    """The last event of an answer: the whole text, what it cites, and how it was made."""

    type: Literal["done"]
    request_id: str
    is_cached: bool  # sent from the answer cache, with no model


# One line of the answer's stream (POST /v1/questions).
type AnswerEvent = TextEvent | ErrorEvent | DoneEvent


async def conclude(engine: AsyncEngine, prepared: "PreparedAsk", answer: str) -> list[AnswerEvent]:
    """Checks the citations, then writes and returns the final event (and any warning)."""
    recorder = prepared.deps.recorder
    events: list[AnswerEvent] = []
    deps = prepared.deps
    grounding = check_grounding(answer, deps.retrieved_entry_ids | deps.holdings.holding_ids)
    try:
        with recorder.step(StepKind.GROUNDING_CHECK):
            if not grounding.is_grounded:
                raise StepFailedError(ErrorType.UNGROUNDED)
    except StepFailedError:
        events.append({"type": "text", "text": ungrounded_warning(answer)})
    done: DoneEvent = {
        "type": "done",
        "request_id": str(recorder.request_id),
        "answer": answer,
        "citations": [str(entry_id) for entry_id in grounding.cited],
        "photos": prepared.deps.photo_ids,
        "is_grounded": grounding.is_grounded,
        "entry_count": deps.entries_covered,
        "is_cached": False,
    }
    status = RequestStatus.SUCCEEDED if grounding.is_grounded else RequestStatus.FAILED
    pulled = Pulled(deps.entry_amounts, deps.totals_seen | deps.holdings.figures)
    await finish_request(engine, prepared, status, done, grade_answer(answer, grounding, pulled))
    return [*events, done]


async def send_cached(
    engine: AsyncEngine, prepared: "PreparedAsk", cached: CachedAnswer
) -> list[AnswerEvent]:
    """A kept answer, sent whole: no model, no spend, recorded as a cache hit."""
    request_id = str(prepared.deps.recorder.request_id)
    done: DoneEvent = {"type": "done", "request_id": request_id, **cached, "is_cached": True}
    await finish_request(engine, prepared, RequestStatus.SUCCEEDED, done)
    return [{"type": "text", "text": cached["answer"]}, done]


async def finish_request(
    engine: AsyncEngine,
    prepared: "PreparedAsk",
    status: RequestStatus,
    done: DoneEvent | None,  # None: a failed answer, which keeps no result
    grades: Sequence[Grade] = (),
) -> None:
    """The final request row, the steps, the grades, the spend, the result kept for repeats,
    and a new grounded answer kept in the cache."""
    recorder = prepared.deps.recorder
    is_hit = prepared.cached is not None
    spent = sum(step.estimated_cost_microusd for step in recorder.steps)
    now = datetime.now(UTC)
    async with engine.begin() as connection:
        await scope_to(connection, prepared.deps.owner)  # the cached answer is the owner's
        await recorder.save(connection, recorder.request_record(status, cache_hit=is_hit))
        await record_grades(connection, [grade.record(recorder.request_id) for grade in grades])
        await add_spend(connection, now, spent)
        if done is None:
            return
        # Two copies of one question can both pass G5 and both answer; the second one's key
        # gives way, so its spend and final row above still commit.
        await connection.execute(
            insert(idempotency_keys)
            .values(
                idempotency_key=prepared.idempotency_key,
                request_id=recorder.request_id,
                response=done,
                created_at=now,
            )
            .on_conflict_do_nothing()
        )
        if status == RequestStatus.SUCCEEDED and not is_hit and prepared.cache_key is not None:
            await keep_answer(connection, prepared.cache_key, done, now)
