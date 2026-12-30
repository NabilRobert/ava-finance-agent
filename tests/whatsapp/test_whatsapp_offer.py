"""What a newcomer on WhatsApp hears about the free month and the price before agreeing (D160)."""

from ava.plans.catalog import PLANS, PlanName
from ava.plans.unpaid import GRACE_DAYS
from bot.offer_lines import whatsapp_offer
from bot.replies import money
from whatsapp.newcomer_lines import ID as NEWCOMER_ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_talk import talk


async def test_a_newcomer_hears_the_price_from_the_catalogue(databases: Databases) -> None:
    async with talk(databases.app, is_paying=True) as chat:
        [guide] = await chat.say(new_lid(), "halo")
    plan = PLANS[PlanName.PRIBADI]
    offer = whatsapp_offer("id")
    assert guide.startswith(f"{NEWCOMER_ID.intro}\n\n{offer}\n\n")
    assert money(plan.price_minor, plan.currency) in offer
    assert f"{GRACE_DAYS} hari" in offer


async def test_while_plans_have_no_start_day_nothing_is_promised(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        [guide] = await chat.say(new_lid(), "halo")
    assert "gratis, satu kali" not in guide
