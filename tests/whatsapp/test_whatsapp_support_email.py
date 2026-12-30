"""The support email on WhatsApp: help's last line, the thanks for a report, and a payment's
proof received or turned down. Nothing when none is set."""

import pytest

from bot.plan_lines import PLAN_LINES
from bot.report_lines import REPORT_LINES
from bot.support_lines import SUPPORT_LINES
from whatsapp.context import Voice
from whatsapp.help_list import help_text

from ..conftest import Databases
from ..support.ava_client import SUPPORT_EMAIL
from ..support.plan_chats import REASON, PayingPerson
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_plan import PAID, PlanTalk
from ..support.whatsapp_talk import talk

LINES = SUPPORT_LINES["id"]
PLAN = PLAN_LINES["id"]
PAYMENT_LINE = LINES.payment.format(email=SUPPORT_EMAIL)


async def test_bantuan_ends_with_the_support_email(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, support_email=SUPPORT_EMAIL) as chat:
        [said] = await chat.say(lid, "bantuan")
    assert said.split("\n\n")[-1] == LINES.help.format(email=SUPPORT_EMAIL)


def test_help_names_no_email_when_none_is_set() -> None:
    assert "Email " not in help_text(Voice("id"), is_reports_on=True, is_assets_open=True)


async def test_a_sent_report_is_thanked_with_the_support_email_under_it(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_reports_on=True, support_email=SUPPORT_EMAIL) as chat:
        for text in ("lapor", "1", "Tombol simpan tidak bisa ditekan"):
            await chat.say(lid, text)
        said = await chat.say(lid, "ya")
    assert said[-1] == f"{REPORT_LINES['id'].sent}\n{LINES.report.format(email=SUPPORT_EMAIL)}"


async def test_a_proof_received_says_where_to_ask(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app, is_paying=True, support_email=SUPPORT_EMAIL) as chat:
        plan = PlanTalk(chat, lid, PayingPerson(databases, user_id))
        await plan.person.signs_up()
        assert await plan.photo(PAID) == [f"{PLAN.proof_kept}\n{PAYMENT_LINE}"]


@pytest.mark.parametrize("text", ["paket", "bantuan"])  # asked for, and as the waiting notice
async def test_a_payment_turned_down_gives_the_reason_then_the_support_email_once(
    databases: Databases, text: str
) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app, is_paying=True, support_email=SUPPORT_EMAIL) as chat:
        await PayingPerson(databases, user_id).is_rejected()
        said = await chat.say(lid, text)
    rejected = f"{PLAN.rejected.format(reason=REASON)}\n{PAYMENT_LINE}"
    assert said.count(rejected) == 1
    assert "\n".join(said).count(PAYMENT_LINE) == 1
