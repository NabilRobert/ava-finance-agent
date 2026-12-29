"""Small talk (D112): a greeting, thanks or a message with no words gets a fixed line in the
question's language, with no model call and no judge, while a question that only starts
with a greeting is read as the question it is. In a follow-up, a bare time of day ("malam")
goes to the agent, which sees the earlier turns; any other greeting is still a greeting."""

import json
import uuid
from dataclasses import replace

import pytest
from sqlalchemy import update

from ava.ask.judge import Judging, finish_judging
from ava.ask.prompts import SMALL_TALK_LINES
from ava.ask.router import Route, route_question
from ava.content.tables import users

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import services_with
from .test_ask_fixed_replies import counting_model
from .test_judge import FakeJudge

SMALL_TALK = (
    # (message, language, the line it is answered with)
    ("Halo Yosan", "id", "greeting"),
    ("hai kak!", "id", "greeting"),
    ("selamat pagi", "id", "greeting"),
    ("Hello", "en", "greeting"),
    ("こんにちは", "ja", "greeting"),
    ("makasih ya", "id", "thanks"),
    ("terima kasih banyak", "id", "thanks"),
    ("Thank you so much!", "en", "thanks"),
    ("ありがとうございます", "ja", "thanks"),
    ("?", "id", "no_words"),
    ("🙂", "id", "no_words"),
    ("👍", "id", "no_words"),
    ("...", "id", "no_words"),
)
OWN_IDS = (uuid.uuid4(), None)


class CountingJudge(FakeJudge):
    """A judge that also holds the answer model's call count, so one object says both."""

    def __init__(self) -> None:
        super().__init__(score=5)
        self.model_calls: list[str] = []


async def _answer(databases: Databases, judge: CountingJudge, message: str, language: str) -> str:
    """The answer to `message` from a person whose saved language is `language`, with a
    judge that samples every answer and a model that counts its calls."""
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        saved = update(users).where(users.c.user_id == user_id).values(language=language)
        await connection.execute(saved)
    services = replace(
        services_with(counting_model(judge.model_calls)),
        judging=Judging(judge, monthly_budget_usd=3.0, sample_rate=1.0),
    )
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(user_id), "question": message}
        response = await client.post("/v1/questions", json=body, headers=headers())
    await finish_judging()
    events = [json.loads(line) for line in response.text.splitlines()]
    return "".join(event.get("text", "") for event in events if event["type"] == "text")


@pytest.mark.usefixtures("japanese_on")
@pytest.mark.parametrize(("message", "language", "kind"), SMALL_TALK)
async def test_small_talk_gets_its_fixed_line_with_no_model_and_no_judge(
    databases: Databases, message: str, language: str, kind: str
) -> None:
    judge = CountingJudge()

    answer = await _answer(databases, judge, message, language)

    assert answer == SMALL_TALK_LINES[kind][language]
    assert (judge.model_calls, judge.seen) == ([], [])


@pytest.mark.parametrize(
    "question",
    ["halo, berapa pengeluaranku bulan ini?", "makasih, saldo emasku berapa?", "pagi ini 35rb?"],
)
def test_a_question_that_starts_with_small_talk_is_not_small_talk(question: str) -> None:
    small_talk = {Route.GREETING, Route.THANKS, Route.NO_WORDS}
    assert route_question(question, False, OWN_IDS).route not in small_talk


def test_every_small_talk_line_points_to_the_help_word() -> None:
    help_words = {"id": "bantuan", "en": "help", "ja": "ヘルプ"}
    for lines in SMALL_TALK_LINES.values():
        assert all(help_words[language] in line for language, line in lines.items())


async def test_the_judge_still_samples_a_refused_piece_of_advice(databases: Databases) -> None:
    """Only small talk skips the judge: a refusal that shouldn't have been is worth grading."""
    judge = CountingJudge()

    await _answer(databases, judge, "Should I buy more gold now?", "en")

    assert len(judge.seen) == 1


@pytest.mark.parametrize("word", ["malam", "pagi", "sore", "siang"])
def test_a_time_of_day_as_a_follow_up_goes_to_the_agent(word: str) -> None:
    assert route_question(word, True, OWN_IDS).route == Route.AGENT


def test_a_time_of_day_with_no_earlier_turns_is_a_greeting() -> None:
    assert route_question("malam", False, OWN_IDS).route == Route.GREETING


@pytest.mark.parametrize("message", ["halo", "hi", "Halo Yosan", "こんにちは", "selamat malam"])
def test_a_greeting_in_a_follow_up_is_still_a_greeting(message: str) -> None:
    assert route_question(message, True, OWN_IDS).route == Route.GREETING


def test_thanks_in_a_follow_up_is_still_thanks() -> None:
    assert route_question("makasih", True, OWN_IDS).route == Route.THANKS


@pytest.mark.parametrize("message", ["hiya", "haiya", "malamya", "sorekak"])
def test_words_glued_to_a_greeting_make_no_greeting(message: str) -> None:
    assert route_question(message, False, OWN_IDS).route == Route.AGENT


@pytest.mark.parametrize("message", ["terimakasih", "tq", "mksh", "sip", "ok", "Oke!"])
def test_short_ways_of_saying_thanks_are_thanks(message: str) -> None:
    assert route_question(message, False, OWN_IDS).route == Route.THANKS


@pytest.mark.parametrize("message", ["siap", "Mantap!", "wkwk", "hehe", "ok sip", "siap kak"])
def test_an_acknowledgement_is_answered_as_thanks(message: str) -> None:
    assert route_question(message, False, OWN_IDS).route == Route.THANKS


@pytest.mark.parametrize("message", ["makasih 20rb", "ok kopi 20rb", "sip, saldo emasku berapa?"])
def test_thanks_with_more_after_it_is_not_thanks(message: str) -> None:
    assert route_question(message, False, OWN_IDS).route != Route.THANKS
