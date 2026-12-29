"""A question a limit turns away counts as refused on Yosan at work (D150, bug 196): its route
stays with the refusal, so it is neither left out as "unknown" nor counted as answered.

Every person and question here is made up for the test.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from ava.activity.ai_share import ShareFilter, ai_share
from ava.ask.answer import AskServices
from ava.limits.rate_limits import PersonLimits

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import scripted_model, services_with

MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}
MODEL_QUESTION = "Berapa ke Toko Kenanga bulan Maret?"  # the agent's, with the model below
PLAIN_QUESTION = "Berapa kopi?"  # code knows every word (D125)
ROOMY_WINDOW = 100  # the 10-minute burst guard out of the way


def _answering(monthly_budget_usd: float = 10.0) -> AskServices:
    model = scripted_model(MARCH, lambda _results: "Toko Kenanga: Rp350.000.")
    return services_with(model, monthly_budget_usd)


def _none_a_day() -> AskServices:
    limits = PersonLimits(questions=ROOMY_WINDOW, questions_per_day=0)
    return replace(_answering(), limits=limits)


async def _asked_and_counted(
    databases: Databases, services: AskServices, question: str
) -> dict[str, int]:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(user_id), "question": question}
        response = await client.post("/v1/questions", json=body, headers=headers())
    assert response.json()["status"] == "refused", response.text
    async with databases.owner.connect() as connection:
        hour = ShareFilter(datetime.now(UTC) - timedelta(hours=1))
        share = await ai_share(connection, hour, plan_questions=None)  # not what this reads
    return {row.group.value: row.count for row in share.groups if row.count}


async def test_a_question_the_spending_cap_turns_away_counts_as_refused(
    databases: Databases,
) -> None:
    counted = await _asked_and_counted(databases, _answering(monthly_budget_usd=0), MODEL_QUESTION)
    assert counted == {"refused": 1}


@pytest.mark.parametrize("question", [MODEL_QUESTION, PLAIN_QUESTION])
async def test_a_question_past_the_days_limit_counts_as_refused(
    databases: Databases, question: str
) -> None:
    assert await _asked_and_counted(databases, _none_a_day(), question) == {"refused": 1}
