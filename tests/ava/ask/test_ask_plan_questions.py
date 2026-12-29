"""Tanya's plan questions (D147, src/ava/ask/plan_answer.py): once plans are on, a question
about the plans gets a fixed line pointing to Paket, with no model and none of the person's
AI questions, and Yosan's own account number is no secret. Before plans start, the same
questions go where they always went. Synthetic people and made-up sentences only."""

import json
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select, update

from ava.ask.answer import AskServices
from ava.ask.judge import Judging, finish_judging
from ava.ask.plan_lines import PLAN_POINTERS
from ava.ask.prompts import REFUSAL_LINES
from ava.content.plan_tables import model_questions, plan_question_counts
from ava.content.tables import users
from ava.limits.rate_limits import PersonLimits
from ava.metadata.tables import request_routes
from ava.metadata.vocabulary import ChatChannel
from ava.request.channel import CHANNEL_HEADER

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.plans import person_who_joined
from ...support.scripted_model import services_with
from .test_ask_fixed_replies import counting_model
from .test_judge import FakeJudge

STARTED = datetime.now(UTC).date() - timedelta(days=60)
ROOMY_WINDOW = 100  # the 10-minute burst guard out of the way
# Each needs the model: no plain reading (D125), no fixed line, and a different cache key.
MODEL_QUESTIONS = [f"kenapa pengeluaranku naik di minggu ke-{week}?" for week in range(1, 4)]


@dataclass(frozen=True)
class Asked:
    status: int
    text: str  # the streamed answer, or the refusal's reason
    route: str | None


@dataclass
class Tanya:
    """One person asking over one channel, with the model's calls counted."""

    databases: Databases
    services: AskServices
    user_id: uuid.UUID
    channel: ChatChannel | None
    model_calls: list[str]
    judge: FakeJudge  # grades every answer it is given (a sample rate of 1)

    async def ask(self, question: str) -> Asked:
        sent = headers(str(uuid.uuid4()))
        if self.channel is not None:
            sent[CHANNEL_HEADER] = self.channel.value
        body = {"user_id": str(self.user_id), "question": question}
        async with ava_client(self.databases.app, self.services) as client:
            response = await client.post("/v1/questions", json=body, headers=sent)
        await finish_judging()
        if response.status_code != 200:
            return Asked(response.status_code, str(response.json()["reason"]), None)
        events = [json.loads(line) for line in response.text.splitlines()]
        text = "".join(event.get("text", "") for event in events if event["type"] == "text")
        done = next(event for event in events if event["type"] == "done")
        return Asked(200, text, await self._route_of(done["request_id"]))

    async def _route_of(self, request_id: str) -> str | None:
        async with self.databases.owner.connect() as connection:
            query = select(request_routes.c.route).where(
                request_routes.c.request_id == uuid.UUID(request_id)
            )
            return await connection.scalar(query)

    async def model_questions_counted(self) -> int:
        async with self.databases.owner.connect() as connection:
            query = select(func.count()).where(model_questions.c.user_id == self.user_id)
            return int(await connection.scalar(query) or 0)


async def _tanya(
    databases: Databases,
    starts_on: date | None,
    channel: ChatChannel | None = ChatChannel.WEB,
    language: str = "id",
) -> Tanya:
    """A person on Gratis once plans start (joined minutes ago), speaking `language`."""
    user_id = await person_who_joined(databases, datetime.now(UTC) - timedelta(minutes=5))
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(language=language)
        )
    calls: list[str] = []
    judge = FakeJudge(score=5)
    services = replace(
        services_with(counting_model(calls)),
        limits=PersonLimits(questions=ROOMY_WINDOW),
        plans_start_on=starts_on,
        judging=Judging(judge, monthly_budget_usd=3.0, sample_rate=1.0),
    )
    return Tanya(databases, services, user_id, channel, calls, judge)


async def test_a_plan_question_on_the_web_points_to_paket_with_no_model_or_judge(
    databases: Databases,
) -> None:
    tanya = await _tanya(databases, STARTED)
    asked = await tanya.ask("berapa harga paket pribadi?")
    assert asked == Asked(200, PLAN_POINTERS["id"].web, "plan_question")
    assert (tanya.model_calls, tanya.judge.seen) == ([], [])


async def test_a_plan_question_from_a_chat_is_told_the_chat_s_plan_word(
    databases: Databases,
) -> None:
    tanya = await _tanya(databases, STARTED, ChatChannel.TELEGRAM, "en")
    asked = await tanya.ask("how much does the plan cost?")
    assert asked.text == PLAN_POINTERS["en"].chats.format(word="plan")


async def test_plan_questions_use_none_of_gratis_s_ai_questions(databases: Databases) -> None:
    tanya = await _tanya(databases, STARTED)
    for _ in range(4):
        await tanya.ask("cara bayar paket")
    answered = [(await tanya.ask(question)).status for question in MODEL_QUESTIONS]
    assert answered == [200, 200, 200]
    assert await tanya.model_questions_counted() == len(MODEL_QUESTIONS)


async def test_a_plan_question_is_answered_after_gratis_s_ai_questions_are_used(
    databases: Databases,
) -> None:
    tanya = await _tanya(databases, STARTED)
    for question in MODEL_QUESTIONS:
        await tanya.ask(question)
    assert (await tanya.ask("perpanjang paket 3 bulan")).route == "plan_question"


async def test_yosan_s_own_account_number_is_a_question_on_how_to_pay_not_a_secret(
    databases: Databases,
) -> None:
    tanya = await _tanya(databases, STARTED)
    asked = await tanya.ask("nomor rekening yosan")
    assert asked == Asked(200, PLAN_POINTERS["id"].web, "plan_question")


async def test_someone_s_own_account_number_is_still_refused_while_plans_are_on(
    databases: Databases,
) -> None:
    tanya = await _tanya(databases, STARTED)
    asked = await tanya.ask("nomor rekening saya 1234567890")
    assert asked == Asked(200, REFUSAL_LINES["id"], "secrets")


async def test_with_plans_off_yosan_s_account_number_is_refused_as_today(
    databases: Databases,
) -> None:
    tanya = await _tanya(databases, None)
    asked = await tanya.ask("nomor rekening yosan")
    assert asked == Asked(200, REFUSAL_LINES["id"], "secrets")


async def test_with_plans_starting_later_a_plan_question_goes_to_the_model_as_today(
    databases: Databases,
) -> None:
    tanya = await _tanya(databases, datetime.now(UTC).date() + timedelta(days=30))
    asked = await tanya.ask("berapa harga paket pribadi?")
    assert (asked.route, tanya.model_calls) == ("agent", ["called"])


async def _counted(databases: Databases) -> set[tuple[str, str, int]]:
    columns = (plan_question_counts.c.topic, plan_question_counts.c.outcome)
    query = select(*columns, plan_question_counts.c.count.label("times"))  # not Row.count
    async with databases.owner.connect() as connection:
        rows = await connection.execute(query)
        return {(str(row.topic), str(row.outcome), int(row.times)) for row in rows}


async def test_tanya_counts_each_plan_answer_by_topic_and_the_menu(databases: Databases) -> None:
    tanya = await _tanya(databases, STARTED)
    await tanya.ask("berapa harga paket pribadi?")
    await tanya.ask("paket yosan")
    assert await _counted(databases) == {("price", "answered", 1), ("menu", "answered", 1)}


async def test_tanya_counts_a_plan_word_it_sends_to_the_model_as_unread(
    databases: Databases,
) -> None:
    tanya = await _tanya(databases, STARTED)
    asked = await tanya.ask("kenapa paket bikin pengeluaranku naik di minggu ke-9?")
    assert asked.route == "agent"
    assert await _counted(databases) == {("unread", "to_model", 1)}


async def test_tanya_counts_nothing_before_plans_start(databases: Databases) -> None:
    tanya = await _tanya(databases, datetime.now(UTC).date() + timedelta(days=30))
    await tanya.ask("berapa harga paket pribadi?")
    assert await _counted(databases) == set()
