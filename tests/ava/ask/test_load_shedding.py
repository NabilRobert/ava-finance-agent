"""Load shedding: a question that would miss the 15 s bar is refused as `overloaded` (N7)."""

import asyncio
import base64
import dataclasses
import json
import uuid

import pytest
from sqlalchemy import select

from ava.ask.answer import AskServices, PreparedAsk, Question, answer_stream, prepare
from ava.ask.load_shedding import LoadShedder
from ava.ask.models import build_ask_services
from ava.ask.record import AnswerEvent
from ava.metadata.tables import requests
from ava.request.gates import Admission, RefusedError
from ava.settings import AvaSettings

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, add_person, ava_client, headers
from ...support.scripted_model import failing_model, scripted_model, services_with

QUESTION = "What did I pay for internet in March?"


def _shedder(slots: int = 1, answer_seconds: float = 5.0) -> LoadShedder:
    return LoadShedder(slots=slots, speed_bar_seconds=15.0, first_guess_seconds=answer_seconds)


def test_questions_are_admitted_while_their_answers_would_meet_the_bar() -> None:
    shedder = _shedder()
    tickets = [shedder.admit() for _ in range(3)]  # finish after 5, 10 and 15 s
    with pytest.raises(RefusedError) as refused:
        shedder.admit()  # would finish after 20 s
    assert refused.value.reason == "overloaded"
    assert len(tickets) == 3


def test_more_model_slots_admit_more_questions() -> None:
    shedder = _shedder(slots=2)
    tickets = [shedder.admit() for _ in range(6)]
    with pytest.raises(RefusedError):
        shedder.admit()
    assert shedder.in_system == len(tickets)


def test_a_released_place_makes_room_again() -> None:
    shedder = _shedder(answer_seconds=8.0)
    first = shedder.admit()
    with pytest.raises(RefusedError):
        shedder.admit()
    first.release()
    first.release()  # releasing twice frees one place, not two
    second = shedder.admit()
    assert (shedder.in_system, second.is_released) == (1, False)


def test_a_free_model_slot_admits_even_after_slow_answers() -> None:
    shedder = _shedder()
    for seconds in (40.0, 40.0, 40.0):  # a cold model on a laptop
        shedder.record(seconds)
    first = shedder.admit()  # nothing waits ahead of it: refusing would only lock Ava out
    with pytest.raises(RefusedError):
        shedder.admit()  # this one would queue behind a 40 s answer
    assert not first.is_released


def test_slow_answers_measured_lower_the_limit() -> None:
    shedder = _shedder(answer_seconds=1.0)
    for seconds in (9.0, 9.0, 10.0, 11.0):
        shedder.record(seconds)
    first = shedder.admit()
    with pytest.raises(RefusedError):
        shedder.admit()  # two answers of about 10 s: past the bar
    assert not first.is_released


def test_a_place_nobody_holds_any_more_is_given_back() -> None:
    shedder = _shedder()
    shedder.admit()  # dropped at once, as when a caller leaves before the answer starts
    assert shedder.in_system == 0


async def test_with_one_model_slot_answers_take_turns() -> None:
    shedder = _shedder()
    order: list[str] = []

    async def answer(name: str) -> None:
        async with shedder.admit().turn():
            order.append(f"{name} starts")
            await asyncio.sleep(0.05)
            order.append(f"{name} ends")

    await asyncio.gather(answer("first"), answer("second"))
    assert order == ["first starts", "first ends", "second starts", "second ends"]
    assert shedder.answer_seconds() < 1.0  # measured now, no longer the 5 s first guess


def _with_shedder(services: AskServices, shedder: LoadShedder) -> AskServices:
    return dataclasses.replace(services, shedder=shedder)


async def test_an_overloaded_question_is_refused_and_recorded(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    shedder = _shedder(answer_seconds=10.0)
    answering = shedder.admit()  # the one slot is busy; the next would finish after 20 s
    services = _with_shedder(services_with(failing_model()), shedder)
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(user_id), "question": QUESTION}
        response = await client.post("/v1/questions", json=body, headers=headers())
    assert (response.status_code, response.json()["reason"]) == (503, "overloaded")
    assert not answering.is_released
    async with databases.owner.connect() as connection:
        recorded = (await connection.execute(select(requests.c.refusal_reason))).scalar_one()
    assert recorded == "overloaded"


async def test_a_cached_answer_is_served_even_when_the_model_is_busy(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    shedder = _shedder()
    services = _with_shedder(
        services_with(scripted_model(None, lambda _results: "Nothing in March.")), shedder
    )
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(user_id), "question": QUESTION}
        await client.post("/v1/questions", json=body, headers=headers())
        busy = [shedder.admit() for _ in range(3)]
        response = await client.post("/v1/questions", json=body, headers=headers())
    done = json.loads(response.text.splitlines()[-1])
    assert (response.status_code, done["is_cached"], len(busy)) == (200, True, 3)


async def _ask_directly(
    databases: Databases, services: AskServices
) -> tuple[PreparedAsk, list[AnswerEvent]]:
    """The prepared question is returned too, so its place isn't freed by being dropped."""
    user_id = await add_person(databases.app)
    admission = Admission(CALLER_KEY, str(uuid.uuid4()), user_id, None)
    prepared = await prepare(databases.app, Question(admission, QUESTION), services)
    assert not isinstance(prepared, dict)
    events = [event async for event in answer_stream(databases.app, prepared, services, QUESTION)]
    return prepared, events


async def test_the_place_is_given_back_after_an_answer(databases: Databases) -> None:
    shedder = _shedder()
    model = scripted_model(None, lambda _results: "Nothing in March.")
    prepared, _ = await _ask_directly(databases, _with_shedder(services_with(model), shedder))
    assert (prepared.ticket is not None, shedder.in_system) == (True, 0)


async def test_the_place_is_given_back_after_a_model_error(databases: Databases) -> None:
    shedder = _shedder()
    services = _with_shedder(services_with(failing_model()), shedder)
    prepared, events = await _ask_directly(databases, services)
    assert (events[-1]["type"], prepared.ticket is not None, shedder.in_system) == (
        "error",
        True,
        0,
    )


def test_the_model_slots_setting_reaches_the_shedder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AVA_MODEL_SLOTS", "1")
    settings = AvaSettings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        master_key=base64.b64encode(b"k" * 32).decode(),
    )
    assert build_ask_services(settings, CALLER_KEY).shedder.slots == 1


async def test_the_question_limit_setting_reaches_the_person_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AVA_QUESTIONS_PER_WINDOW", "11")
    settings = AvaSettings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        master_key=base64.b64encode(b"k" * 32).decode(),
    )
    limits = build_ask_services(settings, CALLER_KEY).limits
    person = uuid.uuid4()
    for _ in range(11):  # one more than the default 10
        await limits.admit_question(person)
