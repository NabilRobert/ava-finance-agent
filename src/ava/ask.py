"""Answering a question (A5-A7): gates, cache, budget, load, the model, streaming, grounding.

`prepare` runs before any answer is sent: the gates (G1-G5), the answer cache, the
spending cap, load shedding, and the first write of the request row. A cached answer
needs no model, so it skips the cap and the line. `answer_stream` then sends the cached
answer, or waits for a model slot and streams the model's words as they come, checks the
citations once the answer is complete, and edits in a warning if it isn't grounded
(phase 4: streaming versus the grounding check). A grounded answer is kept in the cache.
A question asked in an Ask thread brings the turns Ava remembers of it (D37,
chat_memory.py); with any remembered, the cache is skipped both ways. A question in a
language Yosan doesn't answer in is refused at the gate step (D41, languages.py).
"""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from pydantic_ai import Agent
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings
from pydantic_ai.toolsets import AbstractToolset
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.answer_cache import CacheKey, cache_key, find_answer, keep_answer
from ava.answer_tables import TableFiller
from ava.ask_prompts import RULES, SYSTEM_PROMPTS
from ava.ask_tools import AskDeps, ask_toolset
from ava.budget import add_spend, ensure_budget
from ava.categoriser import Categoriser
from ava.chat_memory import RememberedTurn, as_message_history, for_the_judge
from ava.content.tables import idempotency_keys
from ava.deadline import Deadline
from ava.gates import Admission, RefusedError, admit
from ava.graders import Grade, Pulled, grade_answer
from ava.grounding import UNGROUNDED_WARNING, check_grounding
from ava.help_index import Embedder
from ava.judge import AnswerToJudge, Judging, maybe_judge
from ava.languages import is_answer_language
from ava.load_shedding import LoadShedder, Ticket
from ava.metadata.vocabulary import ErrorType, RefusalReason, RequestKind, RequestStatus, StepKind
from ava.metadata.writer import record_grades
from ava.owner_scope import scope_to
from ava.owners import owner_of, owner_today
from ava.rate_limits import PersonLimits
from ava.recording import ModelUsage, Recorder, StepFailedError, model_error_type
from ava.telemetry import MODEL_SPANS_WITHOUT_CONTENT

GENERATE_TIMEOUT_SECONDS = 12.0  # silence from the model; the speed bar is 15 s (N7)
# The whole answer, tool calls included: twice the bar, past which it has failed anyway.
ANSWER_DEADLINE_SECONDS = 30.0


@dataclass(frozen=True)
class AskServices:
    model: Model
    model_name: str  # the price list's name for it
    embedder: Embedder
    embedding_model: str
    caller_key: str
    spend_cap_usd: float
    # In-process by default; through mcp-gateway when AVA_TOOLS_URL is set (src/ava/mcp_tools.py).
    toolset: AbstractToolset[AskDeps] = ask_toolset
    shedder: LoadShedder = field(default_factory=LoadShedder)
    # Guesses categories the word lists can't place (D31); None in tests that don't need it.
    categoriser: "Categoriser | None" = None
    judging: Judging | None = None  # grades a sample of answers (D33); None: no judge
    limits: PersonLimits = field(default_factory=PersonLimits)  # per person (D38, rule 12)


# Loads the thread's earlier turns (D37), called once the gates have let the person in.
Recall = Callable[[AsyncConnection], Awaitable[Sequence[RememberedTurn]]]


@dataclass(frozen=True)
class Question:
    admission: Admission
    text: str
    recall: Recall | None = None  # None: a one-shot question, as the offline suite asks


@dataclass(frozen=True)
class PreparedAsk:
    deps: AskDeps
    today: date
    idempotency_key: str
    # None for a follow-up: an answer that leans on earlier turns is never looked up or kept.
    cache_key: CacheKey | None
    # A hit: the kept answer, sent without the model. A miss: a place in line for the model.
    cached: dict[str, Any] | None
    ticket: Ticket | None
    earlier: Sequence[RememberedTurn] = ()


async def prepare(
    engine: AsyncEngine, question: Question, services: AskServices
) -> PreparedAsk | dict[str, Any]:
    """Gates, cache, cap, load and the first request row; a dict means refused or repeated."""
    admission = question.admission
    recorder = Recorder(admission.user_id, admission.business_id, RequestKind.ASK)
    context = "business" if admission.business_id else "personal"
    deps = AskDeps(
        engine, owner_of(admission), context, recorder, services.embedder, services.embedding_model
    )
    try:
        async with engine.begin() as connection:
            with recorder.step(StepKind.GATE):
                repeat = await admit(connection, admission, services.caller_key)
                if repeat is None:
                    await services.limits.admit_question(admission.user_id)
                    _check_language(question.text)
            if repeat is not None:
                return repeat
            prepared = await _look_up_or_line_up(connection, deps, question, services)
            await recorder.save(connection, recorder.request_record(RequestStatus.RUNNING))
    except RefusedError as refusal:
        return await _refuse(engine, recorder, refusal)
    return prepared


def _check_language(text: str) -> None:
    """D41: English, Indonesian or Japanese; anything else is refused before the cache or model."""
    if not is_answer_language(text):
        raise RefusedError(RefusalReason.UNSUPPORTED_LANGUAGE)


async def _look_up_or_line_up(
    connection: AsyncConnection, deps: AskDeps, question: Question, services: AskServices
) -> PreparedAsk:
    """A cached answer if there is one; otherwise the cap, then a place in the model's line."""
    admission = question.admission
    today = await owner_today(connection, admission.user_id)
    earlier = await question.recall(connection) if question.recall else ()
    key, cached = None, None
    if not earlier:
        with deps.recorder.step(StepKind.CACHE_LOOKUP):
            key = await cache_key(connection, deps.owner, deps.context, today, question.text)
            cached = await find_answer(connection, key, datetime.now(UTC))
    ticket = None
    if cached is None:
        await ensure_budget(connection, services.spend_cap_usd)
        ticket = services.shedder.admit()
    assert admission.idempotency_key is not None  # checked by G1
    return PreparedAsk(deps, today, admission.idempotency_key, key, cached, ticket, earlier)


async def _refuse(engine: AsyncEngine, recorder: Recorder, refusal: RefusedError) -> dict[str, Any]:
    async with engine.begin() as connection:
        await recorder.save(
            connection, recorder.request_record(RequestStatus.REFUSED, refusal.reason)
        )
    return {
        "request_id": str(recorder.request_id),
        "status": "refused",
        "reason": refusal.reason.value,
    }


async def _generate(
    prepared: PreparedAsk, services: AskServices, text: str, answer: list[str]
) -> AsyncGenerator[str]:
    """Streams the answer's words; a timeout or model error becomes a failed step."""
    instructions = f"{SYSTEM_PROMPTS[prepared.deps.context]} {RULES.format(today=prepared.today)}"
    agent = Agent(
        services.model,
        deps_type=AskDeps,
        toolsets=[services.toolset],
        instructions=instructions,
        capabilities=[MODEL_SPANS_WITHOUT_CONTENT],
    )
    with prepared.deps.recorder.step(StepKind.GENERATE) as usage:
        try:
            deadline = Deadline(ANSWER_DEADLINE_SECONDS)
            async with AsyncExitStack() as stack:
                # Tool calls happen while the stream opens, so the opening is bounded too.
                streaming = agent.run_stream(
                    text,
                    message_history=as_message_history(prepared.earlier),
                    deps=prepared.deps,
                    model_settings=ModelSettings(timeout=GENERATE_TIMEOUT_SECONDS),
                )
                run = await deadline.wait(stack.enter_async_context(streaming))
                # The model writes [[entries]]; Yosan fills in the rows (answer_tables.py).
                filler = TableFiller(prepared.deps.pulled_rows)
                async for delta in deadline.each(run.stream_text(delta=True)):
                    if shown := filler.feed(delta):
                        answer.append(shown)
                        yield shown
                if rest := filler.finish():
                    answer.append(rest)
                    yield rest
            spent = run.usage
            usage.append(ModelUsage(services.model_name, spent.input_tokens, spent.output_tokens))
        except StepFailedError:
            raise
        except Exception as error:
            raise StepFailedError(model_error_type(error)) from error


async def answer_stream(
    engine: AsyncEngine, prepared: PreparedAsk, services: AskServices, text: str
) -> AsyncGenerator[dict[str, Any]]:
    """The kept answer, or the model's words as they come once a model slot is free."""
    if prepared.cached is not None:
        for event in await _send_cached(engine, prepared, prepared.cached):
            yield event
        return
    assert prepared.ticket is not None  # every question that missed the cache was admitted
    async with prepared.ticket.turn():
        answer: list[str] = []
        try:
            async for delta in _generate(prepared, services, text, answer):
                yield {"type": "text", "text": delta}
        except StepFailedError:
            await _finish(engine, prepared, RequestStatus.FAILED, None)
            yield {"type": "error", "request_id": str(prepared.deps.recorder.request_id)}
            return
        except (asyncio.CancelledError, GeneratorExit):
            # The caller went away mid-answer: close the request as failed, never leave it
            # running. Cancelled while waiting on the model, the generate step is recorded as
            # cancelled; closed between two words, the model stream is left to PydanticAI.
            await asyncio.shield(_finish(engine, prepared, RequestStatus.FAILED, None))
            raise
        whole = "".join(answer)
        for event in await _conclude(engine, prepared, whole):
            yield event
        entries = prepared.deps.pulled_rows
        judged = AnswerToJudge(
            prepared.deps.recorder, for_the_judge(prepared.earlier, text), entries, whole
        )
        maybe_judge(engine, services.judging, judged)


async def _conclude(
    engine: AsyncEngine, prepared: PreparedAsk, answer: str
) -> list[dict[str, Any]]:
    """Checks the citations, then writes and returns the final event (and any warning)."""
    recorder = prepared.deps.recorder
    events: list[dict[str, Any]] = []
    grounding = check_grounding(answer, prepared.deps.retrieved_entry_ids)
    try:
        with recorder.step(StepKind.GROUNDING_CHECK):
            if not grounding.is_grounded:
                raise StepFailedError(ErrorType.UNGROUNDED)
    except StepFailedError:
        events.append({"type": "text", "text": UNGROUNDED_WARNING})
    done = {
        "type": "done",
        "request_id": str(recorder.request_id),
        "answer": answer,
        "citations": [str(entry_id) for entry_id in grounding.cited],
        "photos": prepared.deps.photo_ids,
        "is_grounded": grounding.is_grounded,
        "is_cached": False,
    }
    status = RequestStatus.SUCCEEDED if grounding.is_grounded else RequestStatus.FAILED
    pulled = Pulled(prepared.deps.entry_amounts, prepared.deps.totals_seen)
    await _finish(engine, prepared, status, done, grade_answer(answer, grounding, pulled))
    return [*events, done]


async def _send_cached(
    engine: AsyncEngine, prepared: PreparedAsk, cached: dict[str, Any]
) -> list[dict[str, Any]]:
    """A kept answer, sent whole: no model, no spend, recorded as a cache hit."""
    request_id = str(prepared.deps.recorder.request_id)
    done = {"type": "done", "request_id": request_id, **cached, "is_cached": True}
    await _finish(engine, prepared, RequestStatus.SUCCEEDED, done)
    return [{"type": "text", "text": cached["answer"]}, done]


async def _finish(
    engine: AsyncEngine,
    prepared: PreparedAsk,
    status: RequestStatus,
    done: dict[str, Any] | None,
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
        await add_spend(connection, now.date(), spent)
        if done is None:
            return
        await connection.execute(
            idempotency_keys.insert().values(
                idempotency_key=prepared.idempotency_key,
                request_id=recorder.request_id,
                response=done,
                created_at=now,
            )
        )
        if status == RequestStatus.SUCCEEDED and not is_hit and prepared.cache_key is not None:
            await keep_answer(connection, prepared.cache_key, done, now)
