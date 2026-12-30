"""The AI judge (D33): a sample of answers graded by a model, after the answer is sent."""

import uuid
from collections.abc import Sequence
from dataclasses import replace
from datetime import date

from pydantic_ai.models.test import TestModel
from sqlalchemy import select

from ava.ask.judge import Judged, Judging, ModelJudge, finish_judging
from ava.content.tables import ledger_entries
from ava.metadata.tables import grades, steps
from ava.request.recording import ModelUsage

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import scripted_model, services_with

MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


class FakeJudge:
    def __init__(self, score: int | None) -> None:
        self.score = score  # None: the call fails
        self.seen: list[tuple[str, int, str]] = []

    async def judge(
        self, question: str, entries: Sequence[dict[str, object]], answer: str
    ) -> Judged:
        self.seen.append((question, len(entries), answer))
        if self.score is None:
            raise TimeoutError
        return Judged(self.score, ModelUsage("gpt-5.4-mini", 400, 20))


async def _ask(databases: Databases, judging: Judging) -> None:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name="Internet",
                amount_minor=350_000,
                currency="IDR",
                occurred_on=date(2026, 3, 12),
            )
        )
    services = replace(
        services_with(scripted_model(MARCH, lambda _results: "Kamu bayar Rp350.000.")),
        judging=judging,
    )
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(user_id), "question": "Berapa internet sebelum April?"}
        await client.post("/v1/questions", json=body, headers=headers())
    await finish_judging()  # the judgement runs after the answer is sent


async def _judge_grades(databases: Databases) -> list[tuple[bool, int | None]]:
    async with databases.owner.connect() as connection:
        rows = await connection.execute(
            select(grades.c.passed, grades.c.score).where(grades.c.grader == "judge")
        )
        return [(passed, score) for passed, score in rows.all()]


async def test_a_sampled_answer_is_judged_on_what_the_model_saw(databases: Databases) -> None:
    judge = FakeJudge(score=5)
    await _ask(databases, Judging(judge, monthly_budget_usd=3.0, sample_rate=1.0))
    assert await _judge_grades(databases) == [(True, 5)]
    assert judge.seen == [("Berapa internet sebelum April?", 1, "Kamu bayar Rp350.000.")]
    async with databases.owner.connect() as connection:
        judge_step = (
            await connection.execute(
                select(steps.c.status, steps.c.input_tokens).where(steps.c.step_kind == "judge")
            )
        ).one()
    assert tuple(judge_step) == ("succeeded", 400)


async def test_a_score_below_four_fails(databases: Databases) -> None:
    await _ask(databases, Judging(FakeJudge(score=3), monthly_budget_usd=3.0, sample_rate=1.0))
    assert await _judge_grades(databases) == [(False, 3)]


async def test_an_answer_outside_the_sample_is_not_judged(databases: Databases) -> None:
    judge = FakeJudge(score=5)
    await _ask(databases, Judging(judge, monthly_budget_usd=3.0, sample_rate=0.0))
    assert (judge.seen, await _judge_grades(databases)) == ([], [])


async def test_nothing_is_judged_once_the_cap_is_spent(databases: Databases) -> None:
    judge = FakeJudge(score=5)
    await _ask(databases, Judging(judge, monthly_budget_usd=0.0, sample_rate=1.0))
    assert judge.seen == []


async def test_a_failed_judgement_is_a_failed_step_and_no_grade(databases: Databases) -> None:
    await _ask(databases, Judging(FakeJudge(score=None), monthly_budget_usd=3.0, sample_rate=1.0))
    async with databases.owner.connect() as connection:
        status = await connection.scalar(select(steps.c.status).where(steps.c.step_kind == "judge"))
    assert (status, await _judge_grades(databases)) == ("failed", [])


async def test_the_model_judge_reads_the_models_score() -> None:
    judge = ModelJudge(TestModel(custom_output_args={"score": 4}), "gpt-5.4-mini")
    judged = await judge.judge("Berapa internet?", [{"transaction_name": "Internet"}], "Rp350.000")
    assert judged.score == 4
