"""Repeats and races of one request (I5): an idempotency key belongs to one person and one
kind of request, and two copies arriving at once both get an answer and are both paid for."""

import asyncio
import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

import ava.entries.drafts
from ava.ask.answer import Question, answer_stream, prepare
from ava.content.tables import model_spend
from ava.gates import Admission
from ava.metadata.tables import requests
from ava.parsing.amount import Currency
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, add_person, ava_client, headers
from tests.support.scripted_model import scripted_model, services_with

QUESTION = "What did I spend on coffee this week?"


def _form(user_id: uuid.UUID) -> dict[str, object]:
    return {
        "user_id": str(user_id),
        "transaction_name": "Kopi",
        "amount_minor": 25_000,
        "occurred_on": "2026-12-01",
    }


async def test_two_people_sending_the_same_key_each_get_their_own_result(
    databases: Databases,
) -> None:
    alice, bob = await add_person(databases.app), await add_person(databases.app)
    shared_key = headers("same-key")
    async with ava_client(databases.app) as client:
        await client.post(
            "/v1/entries/drafts",
            json={"user_id": str(alice), "text": "obat 90rb"},
            headers=shared_key,
        )
        bobs = await client.post(
            "/v1/entries/drafts",
            json={"user_id": str(bob), "text": "kopi 25rb"},
            headers=shared_key,
        )
    assert bobs.json()["transaction_name"] == "kopi"


async def test_a_key_used_for_a_draft_doesnt_answer_a_question(databases: Databases) -> None:
    me = await add_person(databases.app)
    services = services_with(scripted_model(None, lambda _results: "You spent nothing."))
    shared_key = headers("same-key")
    async with ava_client(databases.app, services) as client:
        await client.post(
            "/v1/entries/drafts", json={"user_id": str(me), "text": "kopi 25rb"}, headers=shared_key
        )
        asked = await client.post(
            "/v1/questions", json={"user_id": str(me), "question": "berapa?"}, headers=shared_key
        )
    assert '"type": "done"' in asked.text


async def test_two_copies_of_one_draft_at_once_both_get_the_first_result(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    me = await add_person(databases.app)
    both_past_the_gates = asyncio.Barrier(2)
    real_home_currency = ava.entries.drafts.owner_home_currency

    async def held_home_currency(connection: AsyncConnection, admission: Admission) -> Currency:
        await both_past_the_gates.wait()  # both copies have passed G5 and found no result yet
        return await real_home_currency(connection, admission)

    monkeypatch.setattr(ava.entries.drafts, "owner_home_currency", held_home_currency)
    same_key = headers(str(uuid.uuid4()))
    async with ava_client(databases.app) as client:
        first, second = await asyncio.gather(
            client.post("/v1/entries/drafts/form", json=_form(me), headers=same_key),
            client.post("/v1/entries/drafts/form", json=_form(me), headers=same_key),
        )
    assert (first.status_code, second.status_code) == (200, 200)
    assert first.json()["draft_id"] == second.json()["draft_id"]


async def _total_spend(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return int(await connection.scalar(select(func.sum(model_spend.c.spent_microusd))) or 0)


async def test_two_copies_of_one_question_are_both_finished_and_both_paid_for(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    services = services_with(scripted_model(None, lambda _results: "You spent nothing."))
    admission = Admission(CALLER_KEY, str(uuid.uuid4()), me, None)
    first = await prepare(databases.app, Question(admission, QUESTION), services)
    second = await prepare(databases.app, Question(admission, QUESTION), services)
    assert not isinstance(first, dict) and not isinstance(second, dict)  # both pass G5

    first_events = [
        event async for event in answer_stream(databases.app, first, services, QUESTION)
    ]
    spend_after_first = await _total_spend(databases)
    second_events = [
        event async for event in answer_stream(databases.app, second, services, QUESTION)
    ]

    assert (first_events[-1]["type"], second_events[-1]["type"]) == ("done", "done")
    async with databases.owner.connect() as connection:
        statuses = list((await connection.scalars(select(requests.c.status))).all())
    assert sorted(statuses) == ["succeeded", "succeeded"]
    assert await _total_spend(databases) > spend_after_first
