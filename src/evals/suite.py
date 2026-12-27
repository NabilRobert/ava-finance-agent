"""The offline suite as an Inspect AI task (D34): each case asked of a real Ava, then scored.

The solver asks Ava in-process (her real app, routes, gates, tools and model) over
httpx, with the AI judge on every answer but small talk (D112). The scorers read back
the grades Ava's own run wrote (src/ava/ask/graders.py, src/ava/ask/judge.py), so the
offline and the live graders are the same code, and add the one only a known answer
allows: `right`. `judge_agrees` then says how often the judge's verdict matched the truth.

Inspect needs a model to run a task; this one never calls it ("mockllm/model"). Ava's
own model, from AVA_ANSWER_MODEL, answers and judges.
"""

import json
import uuid
from dataclasses import dataclass
from typing import TypedDict

import httpx
from inspect_ai import Task, task
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.model import ModelOutput
from inspect_ai.scorer import (
    CORRECT,
    INCORRECT,
    NOANSWER,
    Metric,
    SampleScore,
    Score,
    Scorer,
    Target,
    metric,
    scorer,
)
from inspect_ai.solver import Generate, Solver, TaskState, solver
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.ask.judge import finish_judging
from ava.content.cache_tables import answer_cache
from ava.database.owner_scope import owner_for, scope_to
from ava.metadata.tables import grades
from evals.cases import Case
from evals.truth import is_right

REQUEST_TIMEOUT_SECONDS = 60.0
AVA_GRADERS = ("grounded", "numbers_from_tools", "no_leak", "no_advice", "judge")
FOLLOW_UP_CHANNEL = "web"  # where a follow-up case is asked, so its thread is remembered


class AskEvent(TypedDict, total=False):
    """Ava's last streamed event for a question, with only the fields the suite reads."""

    type: str  # "done", "error" or a refusal's
    answer: str
    request_id: str


@dataclass(frozen=True)
class SuiteAva:
    """The Ava the suite asks: her app as an httpx client, her database, her caller key."""

    client: httpx.AsyncClient
    engine: AsyncEngine
    caller_key: str


def _samples(cases: list[Case]) -> list[Sample]:
    return [
        Sample(input=case.question, id=case.case_id, metadata={"kind": case.kind}) for case in cases
    ]


async def _ask(ava: SuiteAva, case: Case) -> AskEvent:
    """Ava's final event for this case: done, error or a refusal. A follow-up is asked in a
    new topic of the person's thread, after its earlier question (D37)."""
    if case.earlier_question is None:
        return await _post_question(ava, case, case.question, channel=None)
    topic = {"user_id": str(case.user_id), "channel": FOLLOW_UP_CHANNEL}
    headers = {"X-Caller-Key": ava.caller_key}
    await ava.client.post("/v1/chat/topics", json=topic, headers=headers)
    await _post_question(ava, case, case.earlier_question, FOLLOW_UP_CHANNEL)
    return await _post_question(ava, case, case.question, FOLLOW_UP_CHANNEL)


async def _post_question(
    ava: SuiteAva,
    case: Case,
    question: str,
    channel: str | None,  # None: a one-shot question, not kept in the thread
) -> AskEvent:
    body: dict[str, str] = {"user_id": str(case.user_id), "question": question}
    if case.business_id is not None:
        body["business_id"] = str(case.business_id)
    if channel is not None:
        body["channel"] = channel
    # A fresh idempotency key per ask, so a repeat run asks again instead of replaying.
    headers = {"X-Caller-Key": ava.caller_key, "Idempotency-Key": uuid.uuid4().hex}
    response = await ava.client.post("/v1/questions", json=body, headers=headers)
    lines = [line for line in response.text.splitlines() if line.strip()]
    return json.loads(lines[-1]) if lines else {"type": "error"}


async def _forget_cached(engine: AsyncEngine, case: Case) -> None:
    """Ava keeps an answer for the same question on the same day; a repeat would replay it
    ungraded. Only the suite's own synthetic owner's answers are dropped."""
    owner = owner_for(case.user_id, case.business_id)
    async with engine.begin() as connection:
        await scope_to(connection, owner)  # row-level security (D38)
        await connection.execute(
            delete(answer_cache).where(answer_cache.c.owner_id == owner.owner_id)
        )


async def _grades_of(engine: AsyncEngine, request_id: str | None) -> dict[str, bool]:
    if request_id is None:
        return {}
    async with engine.connect() as connection:
        rows = await connection.execute(
            select(grades.c.grader, grades.c.passed).where(grades.c.request_id == request_id)
        )
        return {str(grader): bool(passed) for grader, passed in rows.all()}


@solver
def ask_ava(ava: SuiteAva, cases: dict[str, Case]) -> Solver:
    async def solve(state: TaskState, generate: Generate) -> TaskState:
        case = cases[str(state.sample_id)]
        await _forget_cached(ava.engine, case)
        done = await _ask(ava, case)
        await finish_judging()  # the judge runs after the answer; wait for its grade
        answer = str(done.get("answer", ""))
        state.output = ModelOutput.from_content(model="ava", content=answer)
        state.metadata["final_event"] = done.get("type")
        state.metadata["grades"] = await _grades_of(ava.engine, done.get("request_id"))
        state.metadata["right"] = is_right(case, answer)
        return state

    return solve


def _verdict(value: bool | None) -> str:
    return NOANSWER if value is None else (CORRECT if value else INCORRECT)


@metric
def share_passed() -> Metric:
    """Passes over graded cases; a case a scorer can't grade (N) is left out, not failed."""

    def compute(scores: list[SampleScore]) -> float:
        graded = [s.score.value for s in scores if s.score.value != NOANSWER]
        return sum(1 for value in graded if value == CORRECT) / len(graded) if graded else 0.0

    return compute


@scorer(metrics=[share_passed()])
def right() -> Scorer:
    async def score(state: TaskState, target: Target) -> Score:
        return Score(value=_verdict(state.metadata.get("right")))

    return score


def ava_grade(grader: str) -> Scorer:
    """One of Ava's own grades for this answer, as her run wrote it, named after its grader."""

    @scorer(metrics=[share_passed()], name=grader)
    def named() -> Scorer:
        async def score(state: TaskState, target: Target) -> Score:
            grades_given: dict[str, bool] = state.metadata.get("grades", {})
            return Score(value=_verdict(grades_given.get(grader)))

        return score

    return named()


@scorer(metrics=[share_passed()])
def judge_agrees() -> Scorer:
    """Whether the AI judge passed exactly the answers that were right."""

    async def score(state: TaskState, target: Target) -> Score:
        truth = state.metadata.get("right")
        judged = state.metadata.get("grades", {}).get("judge")
        agrees = None if truth is None or judged is None else judged == truth
        return Score(value=_verdict(agrees))

    return score


@task
def ava_answers(ava: SuiteAva, cases: list[Case]) -> Task:
    by_id = {case.case_id: case for case in cases}
    scorers = [right(), *(ava_grade(grader) for grader in AVA_GRADERS), judge_agrees()]
    return Task(
        dataset=MemoryDataset(_samples(cases), name="ava-answers"),
        solver=ask_ava(ava, by_id),
        scorer=scorers,
    )
