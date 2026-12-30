"""The support email on Telegram: help's last line and the thanks for a report, never a payment
(D140), and nothing at all when none is set."""

from pathlib import Path

from bot.report_lines import REPORT_LINES
from bot.support_lines import SUPPORT_LINES
from bot.telegram_plan_lines import rejected_text

from ..conftest import Databases
from ..support.ava_client import SUPPORT_EMAIL
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.plan_chats import PayingPerson

MADE_UP_REPORT = "Tombol simpan tidak bisa ditekan"
MAX_TELEGRAM_CHARS = 4096


async def _send_a_report(talk: Conversation) -> str:
    await talk.person.say("/lapor")
    await talk.person.tap(last_buttons(talk.session)[0])
    await talk.person.say(MADE_UP_REPORT)
    await talk.person.tap(last_buttons(talk.session)[0])
    return talk.seen()[-1]


async def test_help_ends_with_the_support_email(databases: Databases, tmp_path: Path) -> None:
    async with talk_to_bot(databases, tmp_path, support_email=SUPPORT_EMAIL) as talk:
        await talk.agree_and_set_up()
        await talk.person.say("/help")
        said = talk.seen()[-1]
    assert said.split("\n\n")[-1] == SUPPORT_LINES["en"].help.format(email=SUPPORT_EMAIL)
    assert len(said) <= MAX_TELEGRAM_CHARS


async def test_a_sent_report_is_thanked_with_the_support_email_under_it(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(
        databases, tmp_path, is_reports_on=True, support_email=SUPPORT_EMAIL
    ) as talk:
        await talk.agree_and_set_up()
        thanks = await _send_a_report(talk)
    under = SUPPORT_LINES["en"].report.format(email=SUPPORT_EMAIL)
    assert thanks == f"{REPORT_LINES['en'].sent}\n{under}"


async def test_help_names_no_email_when_none_is_set(databases: Databases, tmp_path: Path) -> None:
    async with talk_to_bot(databases, tmp_path) as talk:
        await talk.agree_and_set_up()
        await talk.person.say("/help")
        assert "Need other help?" not in talk.seen()[-1]


async def test_a_payment_turned_down_names_no_support_email_here(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(
        databases, tmp_path, is_paying=True, support_email=SUPPORT_EMAIL
    ) as talk:
        await talk.agree_and_set_up()
        await PayingPerson(databases, await talk.user_id()).is_rejected()
        await talk.person.say("plan")
        said = "\n".join(talk.seen())
    assert rejected_text("en") in said
    assert SUPPORT_EMAIL not in said
