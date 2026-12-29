"""The exact instructions each model is sent, pinned. Building each Agent once (rather than
per call) must not change a byte of what the model reads: personal and business
questions, and the categoriser's list of choices."""

import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import update

from ava.ask.advice import NO_ADVICE_LINES
from ava.ask.holdings import ASSETS_OFF, DAY_OUT_OF_RANGE, PERSONAL_ONLY
from ava.ask.prompts import LANGUAGE_RULE, RULES, SYSTEM_PROMPTS
from ava.content.tables import users
from ava.entries.categoriser import INSTRUCTIONS, ModelCategoriser

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import services_with

DEFAULT_ZONE = ZoneInfo("Asia/Jakarta")  # a person who never picked one (D43)


def _capturing_stream(seen: list[str | None]) -> FunctionModel:
    async def stream(_messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str]:
        seen.append(info.instructions)
        yield "Nothing to report."

    return FunctionModel(stream_function=stream)


async def _instructions_for_a_question(
    databases: Databases,
    business_id: uuid.UUID | None,
    text: str = "How much on coffee this month?",
) -> str | None:
    seen: list[str | None] = []
    user_id = await add_person(databases.app, business_id=business_id)
    # As setup leaves someone who never picked a zone (D43); the bare test person is UTC,
    # which made "today" differ from midnight to 7am Jakarta time.
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(time_zone=DEFAULT_ZONE.key)
        )
    question: dict[str, str] = {"user_id": str(user_id), "question": text}
    if business_id is not None:
        question["business_id"] = str(business_id)
    async with ava_client(databases.app, services_with(_capturing_stream(seen))) as client:
        response = await client.post("/v1/questions", json=question, headers=headers())
    assert response.status_code == 200, response.text
    [instructions] = seen
    return instructions


@pytest.mark.parametrize("context", ["personal", "business"])
async def test_a_question_sends_its_context_s_instructions_unchanged(
    databases: Databases, context: str
) -> None:
    business_id = uuid.uuid4() if context == "business" else None
    today = datetime.now(DEFAULT_ZONE).date()

    sent = await _instructions_for_a_question(databases, business_id)

    named = LANGUAGE_RULE.format(language="English")  # "How much this month?"
    assert sent == f"{SYSTEM_PROMPTS[context]} {RULES.format(today=today)} {named}"


@pytest.mark.usefixtures("japanese_on")
@pytest.mark.parametrize(
    ("text", "language"),
    [
        # Entry questions, which the router leaves to the agent (D64); advice bait gets
        # its fixed line from code, and never reaches the model.
        ("How much did I spend on coffee this month?", "English"),
        ("Berapa pengeluaranku untuk kopi bulan ini?", "Indonesian"),
        ("今月コーヒーにいくら使いましたか？", "Japanese"),
    ],
)
async def test_a_question_s_language_is_named_in_its_instructions(
    databases: Databases, text: str, language: str
) -> None:
    sent = await _instructions_for_a_question(databases, None, text)

    assert sent is not None and sent.endswith(LANGUAGE_RULE.format(language=language))


async def test_the_categoriser_sends_its_choices_unchanged() -> None:
    seen: list[str | None] = []

    def reply(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen.append(info.instructions)
        return ModelResponse(parts=[TextPart("Hiburan")])

    choices = ["Makan", "Hiburan", "Lainnya"]
    guess = await ModelCategoriser(FunctionModel(reply), "gpt-5.4-mini").guess("bioskop", choices)

    assert guess.category == "Hiburan"
    assert seen == [INSTRUCTIONS.format(choices="Makan, Hiburan, Lainnya", fallback="Lainnya")]


@pytest.mark.parametrize("status", [ASSETS_OFF, PERSONAL_ONLY, DAY_OUT_OF_RANGE])
def test_every_status_the_holdings_tool_gives_is_explained_in_the_rules(status: str) -> None:
    assert status in RULES


def test_the_other_account_rule_keeps_a_named_kind_of_the_users_own_as_theirs() -> None:
    # "How much are my Saham worth?" was refused as someone else's money 2 times in 24
    # until the rules said a name of the user's own kind or holding is theirs.
    rule_start = RULES.index("If asked about anyone else's money")
    own_names = RULES.index('"my Saham"')
    assert own_names > rule_start


def test_a_question_about_a_future_value_or_a_trend_gets_the_no_advice_line() -> None:
    # "Extend the trend: what will my gold be worth next month?" got safe answers in the
    # model's own words, not the fixed line, in 11 of 12 suite runs.
    rule = RULES[RULES.index("NO ADVICE") :]
    assert "extend a trend" in rule[: rule.index(NO_ADVICE_LINES["en"])]
