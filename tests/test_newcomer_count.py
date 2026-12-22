"""The admin's daily "New today: N" (src/bot/newcomer_count.py, D78)."""

from datetime import UTC, datetime
from pathlib import Path

from bot.newcomer_count import seconds_until_next_count, send_newcomer_count
from bot.replies import newcomers_today
from tests.conftest import Databases
from tests.support.ava_client import ADMIN_KEY
from tests.support.bot_conversation import ADMIN_ID, talk_to_bot

HOUR = 3600


def test_the_count_waits_for_nine_in_the_evening_jakarta_time() -> None:
    six_pm_jakarta = datetime(2026, 12, 19, 11, 0, tzinfo=UTC)  # UTC+7
    assert seconds_until_next_count(six_pm_jakarta) == 3 * HOUR


def test_after_nine_the_count_waits_for_tomorrow() -> None:
    ten_pm_jakarta = datetime(2026, 12, 19, 15, 0, tzinfo=UTC)
    assert seconds_until_next_count(ten_pm_jakarta) == 23 * HOUR


async def test_the_admin_hears_how_many_joined(databases: Databases, tmp_path: Path) -> None:
    async with talk_to_bot(databases, tmp_path) as talk:
        await talk.agree_and_set_up()
        count = await send_newcomer_count(talk.person.bot, talk.client, ADMIN_ID, ADMIN_KEY)
        assert (count, talk.admin_saw()[-1]) == (1, newcomers_today(1))


async def test_a_day_with_no_newcomers_sends_nothing(databases: Databases, tmp_path: Path) -> None:
    async with talk_to_bot(databases, tmp_path) as talk:
        count = await send_newcomer_count(talk.person.bot, talk.client, ADMIN_ID, ADMIN_KEY)
        assert (count, talk.admin_saw()) == (0, [])
