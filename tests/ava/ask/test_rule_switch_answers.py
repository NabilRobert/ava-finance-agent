"""A code rule switched off (D157) sends its question to the model, through /v1/questions,
and never to the next code reader: with "where_went" off, "habis ke mana?" gets no plain
total. Every code answer stores its rule; the model's store none. Switched off by hand, a
rule stays off with AVA_RULE_WATCH_ON unset (the test services have no watch). Made-up
people and entries."""

import pytest

from ava.metadata.code_rules import CodeRule

from ...conftest import Databases
from ...support.gold_person import person_with_gold
from ...support.recipe_people import ask, person, route_of
from ...support.rule_switching import rule_of, switch_off

# A question, and the rule that answers it while every rule is on.
ANSWERED_BY: list[tuple[str, CodeRule]] = [
    ("habis ke mana?", CodeRule.WHERE_WENT),
    ("pengeluaran desember 2025", CodeRule.PLAIN_QUESTION),
    ("berapa kopi?", CodeRule.RECIPE_TOTAL),
    ("berapa kpoi bulan ini", CodeRule.SECOND_LOOK),
    ("gimana biar hemat", CodeRule.SAVING_TIPS),
]


@pytest.mark.parametrize(("question", "rule"), ANSWERED_BY)
async def test_a_code_answer_stores_its_rule(
    databases: Databases, question: str, rule: CodeRule
) -> None:
    user_id, _ = await person(databases)

    answered = await ask(databases, user_id, question)

    assert (answered.model_calls, await rule_of(databases, answered)) == ([], rule)


@pytest.mark.parametrize(("question", "rule"), ANSWERED_BY)
async def test_a_rule_switched_off_sends_its_question_to_the_model(
    databases: Databases, question: str, rule: CodeRule
) -> None:
    user_id, _ = await person(databases)
    await switch_off(databases, rule)

    answered = await ask(databases, user_id, question)

    assert answered.model_calls != []  # the model's, not the next reader's
    assert answered.text == "The model's own words."
    assert (await route_of(databases, answered), await rule_of(databases, answered)) == (
        "agent",
        None,
    )


async def test_where_went_off_gets_no_plain_answer_by_category(databases: Databases) -> None:
    """D125 also reads this one, by category (bug 216): off, it must not answer instead."""
    user_id, _ = await person(databases)
    on = await ask(databases, user_id, "where did my money go this month")
    await switch_off(databases, CodeRule.WHERE_WENT)

    off = await ask(databases, user_id, "where did my money go this month")

    assert (on.model_calls, await rule_of(databases, on)) == ([], "where_went")
    assert off.model_calls != []
    assert await rule_of(databases, off) is None


async def test_one_rule_off_leaves_the_others_answering(databases: Databases) -> None:
    user_id, _ = await person(databases)
    await switch_off(databases, CodeRule.RECIPE_COUNT)

    answered = await ask(databases, user_id, "berapa kopi?")

    assert (answered.model_calls, await rule_of(databases, answered)) == ([], "recipe_total")


async def test_a_follow_up_has_its_own_rule(databases: Databases) -> None:
    user_id, _ = await person(databases)
    await ask(databases, user_id, "berapa kopi bulan ini", channel="web")

    followed = await ask(databases, user_id, "kalo bulan lalu?", channel="web")

    assert (followed.model_calls, await rule_of(databases, followed)) == ([], "recipe_follow_up")


async def test_a_follow_up_switched_off_goes_to_the_model(databases: Databases) -> None:
    user_id, _ = await person(databases)
    await ask(databases, user_id, "berapa kopi bulan ini", channel="web")
    await switch_off(databases, CodeRule.RECIPE_FOLLOW_UP)

    followed = await ask(databases, user_id, "kalo bulan lalu?", channel="web")

    assert followed.model_calls != []


async def test_holdings_switched_off_go_to_the_model(databases: Databases) -> None:
    user_id = await person_with_gold(databases)
    answered_on = await ask(databases, user_id, "How much is my gold worth?")
    await switch_off(databases, CodeRule.HOLDINGS)

    answered_off = await ask(databases, user_id, "How much is my gold worth?")

    assert (answered_on.model_calls, await rule_of(databases, answered_on)) == ([], "holdings")
    assert answered_off.model_calls != []
    assert await rule_of(databases, answered_off) is None
