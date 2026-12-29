"""A model answer that advises on an investment or a loan (D156 part 1b): shown with the
no-advice line under it, failed, and never kept in the cache, like an ungrounded answer.
Advice on everyday spending ("mending beli yang kecil") is no investment advice and stays as
it is. Every message is made up."""

import json
import uuid

import httpx
from pydantic_ai.messages import ToolReturnPart
from sqlalchemy import select

from ava.ask.advice import NO_ADVICE_LINES
from ava.metadata.tables import requests, steps

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import scripted_model, services_with

QUESTION = "ceritain soal emas aku dong"  # names a thing, asks for no choice: the model's
ADVISING = "Sebaiknya kamu beli emas sekarang, mumpung harganya turun."
EVERYDAY_TIP = "Mending beli kopi sachet daripada kopi kekinian, biar lebih hemat."


class CountedAnswer:
    """The same answer every time, counting how often the model was asked."""

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.calls = 0

    def __call__(self, _results: list[ToolReturnPart]) -> str:
        self.calls += 1
        return self.answer


async def _ask(
    client: httpx.AsyncClient, user_id: uuid.UUID, key: str | None = None
) -> list[dict[str, object]]:
    body = {"user_id": str(user_id), "question": QUESTION}
    if key is not None:
        body["idempotency_key"] = key
    response = await client.post("/v1/questions", json=body, headers=headers())
    return [json.loads(line) for line in response.text.splitlines()]


def _shown(events: list[dict[str, object]]) -> str:
    return "".join(str(event["text"]) for event in events if event["type"] == "text")


async def _asked_twice(databases: Databases, answer: str) -> tuple[list[str], int, list[str]]:
    """What the person saw each time, how often the model was asked, and each request's
    status."""
    counted = CountedAnswer(answer)
    me = await add_person(databases.app)
    async with ava_client(databases.app, services_with(scripted_model(None, counted))) as client:
        shown = [_shown(await _ask(client, me)) for _ in range(2)]
    async with databases.owner.connect() as connection:
        statuses = await connection.scalars(
            select(requests.c.status)
            .where(requests.c.user_id == me)
            .order_by(requests.c.started_at)
        )
        return shown, counted.calls, [str(status) for status in statuses]


async def test_an_advising_answer_gets_the_no_advice_line_and_is_failed(
    databases: Databases,
) -> None:
    shown, _calls, statuses = await _asked_twice(databases, ADVISING)

    assert shown[0].startswith(ADVISING)
    assert shown[0].endswith(NO_ADVICE_LINES["id"])
    assert statuses[0] == "failed"


async def test_an_advising_answer_is_never_kept_in_the_cache(databases: Databases) -> None:
    shown, calls, _statuses = await _asked_twice(databases, ADVISING)

    assert calls == 2  # the second question asked the model again
    assert shown[1].endswith(NO_ADVICE_LINES["id"])


async def test_an_everyday_spending_tip_is_shown_as_it_is_and_kept(databases: Databases) -> None:
    shown, calls, statuses = await _asked_twice(databases, EVERYDAY_TIP)

    assert shown == [EVERYDAY_TIP, EVERYDAY_TIP]
    assert calls == 1  # the second came from the cache
    assert statuses[0] == "succeeded"


async def test_an_advising_answer_fails_its_check_as_advised(databases: Databases) -> None:
    await _asked_twice(databases, ADVISING)
    async with databases.owner.connect() as connection:
        failed = await connection.scalars(
            select(steps.c.error_type).where(steps.c.status == "failed").distinct()
        )
        assert [str(error_type) for error_type in failed] == ["advised"]


async def test_a_repeated_message_gets_the_no_advice_line_again(databases: Databases) -> None:
    """WhatsApp sends a retried message's first answer again from its done event."""
    me = await add_person(databases.app)
    model = scripted_model(None, CountedAnswer(ADVISING))
    async with ava_client(databases.app, services_with(model)) as client:
        await _ask(client, me, key="message-1")
        repeat = await _ask(client, me, key="message-1")

    assert str(repeat[-1]["answer"]).endswith(NO_ADVICE_LINES["id"])
