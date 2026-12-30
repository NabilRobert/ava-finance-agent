"""The watch runs after each code answer and after each 👎 (D157), through Ava's own routes,
in the background, only while AVA_RULE_WATCH_ON is set. Made-up people, entries and answers."""

import asyncio
import json
import uuid
from dataclasses import replace

import pytest

from ava.ask.answer import AskServices
from ava.ask.models import build_ask_services
from ava.ask.rule_watch import RuleWatch
from ava.metadata.code_rules import CodeRule
from ava.settings import AvaSettings

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.recipe_people import person
from ...support.rule_answers import failed, is_off, store_answers, thumbs_down
from ...support.scripted_model import services_with
from .test_ask_fixed_replies import counting_model
from .test_rule_watch import KeptAlerts

RULE = CodeRule.RECIPE_TOTAL
QUESTION = "berapa kopi?"  # a recipe's total (test_rule_switch_answers.py)


def _watched(alerts: KeptAlerts, model_calls: list[str]) -> tuple[AskServices, RuleWatch]:
    watch = RuleWatch(alerts)
    model = counting_model(model_calls)
    services = replace(services_with(model), recipes_on=True, rule_watch=watch)
    return services, watch


async def _ask_and_rate(
    databases: Databases, services: AskServices, user_id: uuid.UUID, rating: str | None
) -> None:
    async with ava_client(databases.app, services) as client:
        asked = {"user_id": str(user_id), "question": QUESTION}
        response = await client.post("/v1/questions", json=asked, headers=headers())
        request_id = json.loads(response.text.splitlines()[-1])["request_id"]
        if rating is not None:
            body = {"user_id": str(user_id), "rating": rating}
            path = f"/v1/questions/{request_id}/feedback"
            rated = await client.post(path, json=body, headers=headers())
            assert rated.status_code == 200, rated.text


async def _settled(watch: RuleWatch) -> None:
    await asyncio.gather(*watch.running)


async def test_a_code_answer_starts_its_rule_s_review(databases: Databases) -> None:
    user_id, _ = await person(databases)
    await store_answers(databases.app, RULE, failed(3))
    alerts, model_calls = KeptAlerts(), list[str]()
    services, watch = _watched(alerts, model_calls)

    await _ask_and_rate(databases, services, user_id, None)
    await _settled(watch)
    later_calls: list[str] = []
    later, _ = _watched(KeptAlerts(), later_calls)  # another process, or this one a minute on
    await _ask_and_rate(databases, later, user_id, None)

    assert await is_off(databases.app, RULE)
    assert len(alerts.sent) == 1
    assert (model_calls, len(later_calls)) == ([], 1)


async def test_a_thumbs_down_starts_its_answer_s_rule_review(databases: Databases) -> None:
    user_id, _ = await person(databases)
    people = [uuid.uuid4(), uuid.uuid4(), uuid.uuid4()]
    await store_answers(databases.app, RULE, thumbs_down([*people, people[0]]))
    alerts, model_calls = KeptAlerts(), list[str]()
    services, watch = _watched(alerts, model_calls)

    await _ask_and_rate(databases, services, user_id, None)
    await _settled(watch)
    still_on = not await is_off(databases.app, RULE)
    await _ask_and_rate(databases, services, user_id, "down")
    await _settled(watch)

    assert still_on and await is_off(databases.app, RULE)


async def test_with_the_watch_unset_nothing_is_reviewed(databases: Databases) -> None:
    user_id, _ = await person(databases)
    await store_answers(databases.app, RULE, failed(3))
    services = replace(services_with(counting_model([])), recipes_on=True)

    await _ask_and_rate(databases, services, user_id, "down")

    assert not await is_off(databases.app, RULE)


def test_the_watch_is_built_only_when_its_setting_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AVA_RULE_WATCH_ON", raising=False)
    unset = build_ask_services(AvaSettings(_env_file=None), "caller")  # pyright: ignore[reportCallIssue] -- pydantic-settings' own init argument
    monkeypatch.setenv("AVA_RULE_WATCH_ON", "true")
    on = build_ask_services(AvaSettings(_env_file=None), "caller")  # pyright: ignore[reportCallIssue] -- as above

    assert (unset.rule_watch, isinstance(on.rule_watch, RuleWatch)) == (None, True)
