""" "ya" makes a request only at the price it answered (bug 192): Ava prices a request as it
makes it, so a price changed since it was said is said again rather than charged."""

from collections.abc import AsyncGenerator
from dataclasses import replace

import pytest

from ava.payments import choices
from ava.plans import catalog
from ava.plans.catalog import PlanName
from bot.plan_lines import PLAN_LINES
from whatsapp.plan_sign_up_lines import PLAN_SIGN_UP_LINES

from ..conftest import Databases
from ..support.plan_chats import PayingPerson
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_plan import PlanTalk
from ..support.whatsapp_talk import talk

ID = PLAN_SIGN_UP_LINES["id"]
TOLD_AMOUNT = 120_000  # three months at Pribadi's Rp40.000
PRICED = ID.confirm.format(months=3, amount="Rp120.000", yes="ya", cancel="batal")
REPRICED = ID.confirm.format(months=3, amount="Rp150.000", yes="ya", cancel="batal")


@pytest.fixture
async def plan(databases: Databases) -> AsyncGenerator[PlanTalk]:
    user_id, lid = await connected_person(databases.app)
    person = PayingPerson(databases, user_id)
    await person.can_sign_up()
    async with talk(databases.app, is_paying=True) as chat:
        yield PlanTalk(chat, lid, person)


async def _is_told_the_price(plan: PlanTalk) -> None:
    await plan.say("perpanjang")
    assert await plan.say("3") == [PRICED]


async def test_ya_at_the_price_just_told_makes_the_request_at_it(plan: PlanTalk) -> None:
    await _is_told_the_price(plan)
    await plan.say("ya")
    assert (await plan.person.newest()).amount_minor == TOLD_AMOUNT


async def test_a_price_changed_before_ya_is_said_again_and_nothing_is_made(
    plan: PlanTalk, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _is_told_the_price(plan)
    pribadi = catalog.PLANS[PlanName.PRIBADI]
    monkeypatch.setitem(catalog.PLANS, PlanName.PRIBADI, replace(pribadi, price_minor=50_000))
    assert await plan.say("ya") == [f"{ID.price_changed} {REPRICED}"]
    assert await plan.person.requests() == 0


async def test_with_a_request_open_ya_says_where_it_stands_whatever_the_price(
    plan: PlanTalk, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _is_told_the_price(plan)
    await plan.person.signs_up()
    pribadi = catalog.PLANS[PlanName.PRIBADI]
    monkeypatch.setitem(catalog.PLANS, PlanName.PRIBADI, replace(pribadi, price_minor=50_000))
    said = await plan.say("ya")
    to_pay = PLAN_LINES["id"].to_pay
    assert to_pay.format(months=1, amount="Rp40.000", web="web") in said


async def test_a_length_no_longer_sold_before_ya_gets_the_lengths_and_nothing_is_made(
    plan: PlanTalk, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _is_told_the_price(plan)
    monkeypatch.setattr(choices, "SIGN_UP_MONTHS", (1, 6, 12))
    said = await plan.say("ya")
    assert said[0].startswith(ID.not_sold)
    assert "*3*" not in said[0]
    assert await plan.person.requests() == 0
