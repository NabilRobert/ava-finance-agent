"""A complaint about Yosan through Ask (D158): the fixed line for the person's channel, with
no model, no judge and no question spent, plans on or off. The kind line comes first, a
message about the price or a payment stays a plan question, and with reports off or the rule
switched off the message goes on as before. Made-up people and messages."""

from dataclasses import replace
from datetime import date

import pytest

from ava.ask.complaint_lines import complaint_line
from ava.ask.complaints import ComplaintKind, read_complaint
from ava.ask.kind_line import kind_text
from ava.limits.rate_limits import PersonLimits
from ava.metadata.code_rules import CodeRule
from ava.metadata.vocabulary import ChatChannel

from ...conftest import Databases
from ...support.rule_switching import switch_off
from .test_ask_plan_questions import (
    STARTED,
    Tanya,
    _tanya,  # pyright: ignore[reportPrivateUsage]  # the plan questions' own person, shared
)

COMPLAINT = "jawabannya salah"
ONE_A_DAY = PersonLimits(questions=100, questions_per_day=1)


async def _asker(
    databases: Databases,
    starts_on: date | None = None,
    channel: ChatChannel | None = ChatChannel.WEB,
    language: str = "id",
) -> Tanya:
    tanya = await _tanya(databases, starts_on, channel, language)
    return replace(tanya, services=replace(tanya.services, reports_on=True))


@pytest.mark.parametrize("starts_on", [None, STARTED])
@pytest.mark.parametrize(
    ("message", "language", "kind"),
    [
        ("aplikasinya gak bisa dibuka", "id", "broken"),
        ("yosan error terus", "id", "broken"),
        ("kok salah sih", "id", "wrong"),
        ("kecewa sama yosan", "id", "unhappy"),
        ("the app keeps crashing", "en", "broken"),
        ("wrong again", "en", "wrong"),
        ("you're useless", "en", "unhappy"),
    ],
)
async def test_a_complaint_gets_its_line_with_no_model_or_judge_plans_on_or_off(
    databases: Databases, starts_on: date | None, message: str, language: str, kind: ComplaintKind
) -> None:
    tanya = await _asker(databases, starts_on, language=language)
    asked = await tanya.ask(message)
    assert asked.text == complaint_line(kind, language, ChatChannel.WEB)
    assert (asked.route, tanya.model_calls, tanya.judge.seen) == ("complaint", [], [])


@pytest.mark.parametrize("channel", [*ChatChannel, None])
async def test_each_channel_is_told_its_own_way_to_report(
    databases: Databases, channel: ChatChannel | None
) -> None:
    tanya = await _asker(databases, channel=channel)
    assert (await tanya.ask(COMPLAINT)).text == complaint_line("wrong", "id", channel)


async def test_a_complaint_is_answered_past_the_days_limit_and_never_counted(
    databases: Databases,
) -> None:
    tanya = await _asker(databases)
    tanya = replace(tanya, services=replace(tanya.services, limits=ONE_A_DAY))
    before = [(await tanya.ask(COMPLAINT)).status for _ in range(2)]
    question = await tanya.ask("kenapa pengeluaranku naik?")
    refused = await tanya.ask("kenapa pengeluaranku turun?")
    after = await tanya.ask(COMPLAINT)
    assert (before, question.status) == ([200, 200], 200)  # neither complaint was counted
    assert (refused.status, refused.text) == (429, "daily_limit")
    assert after.route == "complaint"


@pytest.mark.parametrize("message", ["yosan mahal banget", "aku udah bayar tapi yosan error"])
async def test_a_complaint_about_the_price_or_a_payment_stays_a_plan_question(
    databases: Databases, message: str
) -> None:
    tanya = await _asker(databases, STARTED)
    assert (await tanya.ask(message)).route == "plan_question"


CANT_OPEN_THE_WEB = ["websitenya gak bisa dibuka", "situsnya ga kebuka"]


@pytest.mark.parametrize("message", CANT_OPEN_THE_WEB)
async def test_cant_open_the_website_gets_the_web_access_line_where_plans_apply(
    databases: Databases, message: str
) -> None:
    """Bug 258: the web-access line says how to get in; Yosan down stays a complaint."""
    tanya = await _asker(databases, STARTED)
    assert (await tanya.ask(message)).route == "plan_question"
    assert (await tanya.ask("yosan down ya")).route == "complaint"


@pytest.mark.parametrize("message", CANT_OPEN_THE_WEB)
async def test_cant_open_the_website_stays_a_complaint_where_plans_dont_apply(
    databases: Databases, message: str
) -> None:
    tanya = await _asker(databases)
    assert (await tanya.ask(message)).route == "complaint"


async def test_the_kind_line_comes_before_a_complaint(databases: Databases) -> None:
    tanya = await _asker(databases, STARTED)
    message = "i'm useless, yosan error terus"
    assert read_complaint(message) == "broken"  # both readers would take it
    assert (await tanya.ask(message)).text == kind_text("plain", "id")


async def test_right_after_an_answer_it_is_still_a_complaint(databases: Databases) -> None:
    tanya = await _asker(databases)
    await tanya.ask("kenapa pengeluaranku naik?")
    assert (await tanya.ask(COMPLAINT)).route == "complaint"


async def test_with_reports_off_a_complaint_goes_to_the_model_as_before(
    databases: Databases,
) -> None:
    tanya = await _tanya(databases, None)
    assert (await tanya.ask(COMPLAINT)).route == "agent"
    assert tanya.model_calls == ["called"]


async def test_with_its_rule_off_a_complaint_goes_to_the_model_as_before(
    databases: Databases,
) -> None:
    tanya = await _asker(databases)
    await switch_off(databases, CodeRule.COMPLAINT)
    assert (await tanya.ask(COMPLAINT)).route == "agent"
    assert tanya.model_calls == ["called"]


async def test_a_message_near_a_complaint_still_goes_to_the_model(databases: Databases) -> None:
    tanya = await _asker(databases)
    for message in ("uangku hilang", "kok boros banget aku", "jawabannya salah?"):
        assert (await tanya.ask(message)).route != "complaint"
