"""Answering a question (A5-A7): gates, budget, the model with its tools, streaming, grounding.

`prepare` runs before any answer is sent: the gates (G1-G5), the spending
cap, and the first write of the request row. `answer_stream` then streams
the model's words as they come, checks the citations once the answer is
complete, and edits in a warning if it isn't grounded (phase 4: streaming
versus the grounding check).
"""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from pydantic_ai import Agent
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings
from pydantic_ai.toolsets import AbstractToolset
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.ask_tools import AskDeps, ask_toolset
from ava.attach import owner_of
from ava.budget import add_spend, ensure_budget
from ava.content.tables import idempotency_keys, users
from ava.gates import Admission, RefusedError, admit
from ava.grounding import UNGROUNDED_WARNING, check_grounding
from ava.help_index import Embedder
from ava.metadata.vocabulary import ErrorType, RequestKind, RequestStatus, StepKind
from ava.recording import ModelUsage, Recorder, StepFailedError

GENERATE_TIMEOUT_SECONDS = 12.0  # the speed bar is 15 s for the whole answer (N7)

SYSTEM_PROMPTS = {
    "personal": "You are Ava, a helper for one person's own money.",
    "business": "You are Ava, a helper for a small business's money, answering one of its members.",
}
RULES = (
    "Today is {today} for this user. Answer from the user's entries and Ava's help only, using "
    "the tools. Amounts are in minor units of their currency (for IDR, 1 unit; for USD, cents); "
    "never add different currencies together. Cite every entry you use as [entry:<entry_id>]. "
    "If the entries don't answer the question, say so. Keep answers short."
)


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


@dataclass(frozen=True)
class Question:
    admission: Admission
    text: str


@dataclass(frozen=True)
class PreparedAsk:
    deps: AskDeps
    today: date
    idempotency_key: str


async def _owner_today(connection: AsyncConnection, user_id: uuid.UUID) -> date:
    zone = await connection.scalar(select(users.c.time_zone).where(users.c.user_id == user_id))
    return datetime.now(ZoneInfo(zone or "UTC")).date()


async def prepare(
    engine: AsyncEngine, question: Question, services: AskServices
) -> PreparedAsk | dict[str, Any]:
    """Gates, cap and the first request row; a dict means refused or repeated."""
    admission = question.admission
    recorder = Recorder(admission.user_id, admission.business_id, RequestKind.ASK)
    try:
        async with engine.begin() as connection:
            with recorder.step(StepKind.GATE):
                repeat = await admit(connection, admission, services.caller_key)
            if repeat is not None:
                return repeat
            await ensure_budget(connection, services.spend_cap_usd)
            today = await _owner_today(connection, admission.user_id)
            await recorder.save(connection, recorder.request_record(RequestStatus.RUNNING))
    except RefusedError as refusal:
        async with engine.begin() as connection:
            await recorder.save(
                connection, recorder.request_record(RequestStatus.REFUSED, refusal.reason)
            )
        return {
            "request_id": str(recorder.request_id),
            "status": "refused",
            "reason": refusal.reason.value,
        }
    context = "business" if admission.business_id else "personal"
    deps = AskDeps(
        engine, owner_of(admission), context, recorder, services.embedder, services.embedding_model
    )
    assert admission.idempotency_key is not None  # checked by G1
    return PreparedAsk(deps, today, admission.idempotency_key)


def _model_error_type(error: BaseException) -> ErrorType:
    """A timeout anywhere in the chain is a timeout: PydanticAI wraps it in ModelAPIError."""
    cause: BaseException | None = error
    while cause is not None:
        if isinstance(cause, TimeoutError) or type(cause).__name__ == "APITimeoutError":
            return ErrorType.TIMEOUT
        cause = cause.__cause__ or cause.__context__
    return ErrorType.MODEL_ERROR


async def _generate(
    prepared: PreparedAsk, services: AskServices, text: str, answer: list[str]
) -> AsyncGenerator[str]:
    """Streams the answer's words; a timeout or model error becomes a failed step."""
    instructions = f"{SYSTEM_PROMPTS[prepared.deps.context]} {RULES.format(today=prepared.today)}"
    agent = Agent(
        services.model, deps_type=AskDeps, toolsets=[services.toolset], instructions=instructions
    )
    with prepared.deps.recorder.step(StepKind.GENERATE) as usage:
        try:
            async with agent.run_stream(
                text,
                deps=prepared.deps,
                model_settings=ModelSettings(timeout=GENERATE_TIMEOUT_SECONDS),
            ) as run:
                async for delta in run.stream_text(delta=True):
                    answer.append(delta)
                    yield delta
            spent = run.usage
            usage.append(ModelUsage(services.model_name, spent.input_tokens, spent.output_tokens))
        except StepFailedError:
            raise
        except Exception as error:
            raise StepFailedError(_model_error_type(error)) from error


async def answer_stream(
    engine: AsyncEngine, prepared: PreparedAsk, services: AskServices, text: str
) -> AsyncGenerator[dict[str, Any]]:
    answer: list[str] = []
    recorder = prepared.deps.recorder
    try:
        async for delta in _generate(prepared, services, text, answer):
            yield {"type": "text", "text": delta}
    except StepFailedError:
        await _finish(engine, prepared, RequestStatus.FAILED, None)
        yield {"type": "error", "request_id": str(recorder.request_id)}
        return
    except (asyncio.CancelledError, GeneratorExit):
        # The caller went away mid-answer: close the request as failed, never leave it running.
        # Cancelled while waiting on the model, the generate step is recorded as cancelled;
        # closed between two words, the model stream is left to PydanticAI to close.
        await asyncio.shield(_finish(engine, prepared, RequestStatus.FAILED, None))
        raise
    grounding = check_grounding("".join(answer), prepared.deps.retrieved_entry_ids)
    try:
        with recorder.step(StepKind.GROUNDING_CHECK):
            if not grounding.is_grounded:
                raise StepFailedError(ErrorType.UNGROUNDED)
    except StepFailedError:
        yield {"type": "text", "text": UNGROUNDED_WARNING}
    done = {
        "type": "done",
        "request_id": str(recorder.request_id),
        "answer": "".join(answer),
        "citations": [str(entry_id) for entry_id in grounding.cited],
        "photos": prepared.deps.photo_ids,
        "is_grounded": grounding.is_grounded,
    }
    status = RequestStatus.SUCCEEDED if grounding.is_grounded else RequestStatus.FAILED
    await _finish(engine, prepared, status, done)
    yield done


async def _finish(
    engine: AsyncEngine, prepared: PreparedAsk, status: RequestStatus, done: dict[str, Any] | None
) -> None:
    """The final request row, the steps, the spend, and the result kept for repeats."""
    recorder = prepared.deps.recorder
    spent = sum(step.estimated_cost_microusd for step in recorder.steps)
    async with engine.begin() as connection:
        await recorder.save(connection, recorder.request_record(status, cache_hit=False))
        await add_spend(connection, datetime.now(UTC).date(), spent)
        if done is not None:
            await connection.execute(
                idempotency_keys.insert().values(
                    idempotency_key=prepared.idempotency_key,
                    request_id=recorder.request_id,
                    response=done,
                    created_at=datetime.now(UTC),
                )
            )
