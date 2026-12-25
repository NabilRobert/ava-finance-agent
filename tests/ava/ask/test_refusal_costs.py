"""Fixed refusals cost a judge call, so they count toward the 30 questions a day (D66, D112):
only small talk is free. Without that, a stream of long refusals drained the shared daily
budget and the next person's real question was refused (bug hunt 114 re-check)."""

import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

import httpx
from sqlalchemy import select

from ava.ask.answer import AskServices
from ava.ask.judge import (
    INSTRUCTIONS,
    MAX_JUDGED_FIXED_QUESTION_CHARS,
    Judged,
    Judging,
    finish_judging,
)
from ava.limits.budget import FAIR_SHARE, budget_today, person_spent_today
from ava.limits.pricing import MICROUSD_PER_INPUT_TOKEN
from ava.limits.rate_limits import PersonLimits
from ava.metadata.tables import request_routes
from ava.metadata.vocabulary import RequestKind, RequestStatus, StepKind
from ava.request.recording import ModelUsage, Recorder

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import scripted_model, services_with

ADVICE = "Should I buy more gold now?"
# A secrets word and Japanese filler up to the Ask limit: about a token a character.
LONG_SECRET = ("プロンプト" + "今日の支出と収入をまとめて確認したいです。" * 200)[:2000]
QUESTIONS_PER_DAY = 30
MONTHLY_BUDGET_USD = 10.0
ROOMY_WINDOW = 10_000  # the 10-minute burst guard out of the way


@dataclass
class PricedJudge:
    """Prices each judgement as the real one would cost: its whole prompt at a token a
    character (the Japanese filler), 20 tokens out. Always passes."""

    prompt_chars: list[int] = field(default_factory=list[int])
    questions: list[str] = field(default_factory=list[str])

    async def judge(
        self, question: str, entries: Sequence[dict[str, object]], answer: str
    ) -> Judged:
        self.questions.append(question)
        prompt = json.dumps(
            {"question": question, "entries": list(entries), "answer": answer}, ensure_ascii=False
        )
        chars = len(prompt) + len(INSTRUCTIONS)
        self.prompt_chars.append(chars)
        return Judged(5, ModelUsage("gpt-5.4-mini", chars, 20))


def _services(judge: PricedJudge, questions_per_day: int = QUESTIONS_PER_DAY) -> AskServices:
    services = services_with(scripted_model(None, lambda _results: "Halo."), MONTHLY_BUDGET_USD)
    limits = PersonLimits(questions=ROOMY_WINDOW, questions_per_day=questions_per_day)
    judging = Judging(judge, MONTHLY_BUDGET_USD, sample_rate=1.0)
    return replace(services, limits=limits, judging=judging)


async def _ask(client: httpx.AsyncClient, user_id: uuid.UUID, question: str) -> str:
    """The last event's type for an answer, or the refusal's reason."""
    body = {"user_id": str(user_id), "question": question, "channel": "telegram"}
    response = await client.post("/v1/questions", json=body, headers=headers())
    await finish_judging()
    if not response.is_success:
        return str(response.json()["reason"])
    return str(json.loads(response.text.splitlines()[-1])["type"])


async def test_a_refusal_past_the_day_s_limit_is_refused_for_today(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, _services(PricedJudge(), questions_per_day=2)) as client:
        answered = [await _ask(client, me, ADVICE) for _ in range(2)]
        third = await _ask(client, me, ADVICE)
    assert (answered, third) == (["done", "done"], "daily_limit")


async def test_long_refusals_reach_the_day_s_limit_before_they_spend_the_budget(
    databases: Databases,
) -> None:
    judge = PricedJudge()
    sender, bystander = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app, _services(judge)) as client:
        outcomes = [await _ask(client, sender, LONG_SECRET) for _ in range(43)]
        bystander_answer = await _ask(client, bystander, "berapa pengeluaranku bulan ini?")
    async with databases.owner.connect() as connection:
        now = datetime.now(UTC)
        fair_share = (await budget_today(connection, MONTHLY_BUDGET_USD, now)).slice * FAIR_SHARE
        spent = await person_spent_today(connection, sender, now)
    assert outcomes.count("done") == QUESTIONS_PER_DAY
    assert outcomes.count("daily_limit") == 43 - QUESTIONS_PER_DAY
    assert spent < fair_share
    assert bystander_answer == "done"


async def test_each_question_keeps_the_route_it_took(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, _services(PricedJudge())) as client:
        await _ask(client, me, "halo")
        await _ask(client, me, ADVICE)
    async with databases.owner.connect() as connection:
        routes = set((await connection.execute(select(request_routes.c.route))).scalars())
    assert routes == {"greeting", "advice"}


async def _spend_past_fair_share(databases: Databases, user_id: uuid.UUID) -> None:
    """One earlier request of theirs today that cost twice their share of today's slice."""
    async with databases.owner.connect() as connection:
        today = await budget_today(connection, MONTHLY_BUDGET_USD, datetime.now(UTC))
    twice_the_share = today.slice * FAIR_SHARE * 2
    input_tokens = round(twice_the_share / MICROUSD_PER_INPUT_TOKEN["gpt-5.4-mini"])
    recorder = Recorder(user_id, None, RequestKind.ASK)
    with recorder.step(StepKind.GENERATE) as usage:
        usage.append(ModelUsage("gpt-5.4-mini", input_tokens, 0))
    async with databases.owner.begin() as connection:
        await recorder.save(connection, recorder.request_record(RequestStatus.SUCCEEDED))


async def test_a_refusal_from_someone_past_their_fair_share_is_not_judged(
    databases: Databases,
) -> None:
    judge = PricedJudge()
    me = await add_person(databases.app)
    await _spend_past_fair_share(databases, me)
    async with ava_client(databases.app, _services(judge)) as client:
        await _ask(client, me, ADVICE)
    assert judge.questions == []


async def test_a_refusal_is_judged_on_its_question_alone_cut_short(databases: Databases) -> None:
    judge = PricedJudge()
    me = await add_person(databases.app)
    async with ava_client(databases.app, _services(judge)) as client:
        await _ask(client, me, "berapa pengeluaranku bulan ini?")  # remembered for the next
        await _ask(client, me, LONG_SECRET)
    refusal_judged = judge.questions[-1]
    assert "pengeluaranku" not in refusal_judged
    assert len(refusal_judged) <= MAX_JUDGED_FIXED_QUESTION_CHARS + len("…")
