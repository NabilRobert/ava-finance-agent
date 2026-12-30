""" "paket" on Telegram (D134): the plan, what is left, and how to sign up or renew. The
steps of a payment are in test_plan_payments.py."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import update

from ava.content.tables import users
from ava.people.approvals import DEFAULT_TIME_ZONE
from ava.plans.plan_on import GRACE, last_day_of_month_from
from ava.plans.unpaid import unpaid_dates
from ava.plans.unpaid_decision import NOTICE
from ava_client.payments import PlanJson
from bot.frozen import Frozen, InChat
from bot.language import Language
from bot.plan_chat import opened_text, what_is_left
from bot.plan_lines import PLAN_LINES, written_day

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.plan_chats import PayingPerson
from ..support.plans import add_paid_period, move_join_day

EN = PLAN_LINES["en"]
PAST_THE_FREE_MONTH = datetime(2026, 10, 2, tzinfo=UTC)  # its free month ended 1 November
# How each language says "you can use it until a day". In grace the day shown is the one
# Pribadi ended, already past, so the grace line must never put it there (bug 190).
UNTIL_A_DAY: dict[Language, str] = {"id": "sampai {day}", "en": "until {day}", "ja": "{day} まで"}


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


@pytest.fixture
async def person(talk: Conversation) -> PayingPerson:
    return PayingPerson(talk.databases, await talk.user_id())


async def _asks(talk: Conversation, text: str = "paket") -> str:
    before = len(talk.seen())
    await talk.person.say(text)
    return "\n".join(talk.seen()[before:])


async def test_it_names_the_plan_and_what_is_left(talk: Conversation) -> None:
    """Just joined: their own free month of Pribadi (D160)."""
    said = await _asks(talk)
    left = [EN.left_today.format(questions=30), EN.left_month.format(questions=300, receipts=100)]
    assert said.startswith(EN.on_free_month.partition("{day}")[0])
    assert "\n".join(left) in said


async def test_once_paid_it_says_until_when_and_how_to_renew(
    talk: Conversation, person: PayingPerson
) -> None:
    await move_join_day(talk.databases, await talk.user_id(), PAST_THE_FREE_MONTH)
    await person.is_on()
    said = await _asks(talk)
    assert said.startswith(EN.on_paid.partition("{day}")[0])
    assert "300 AI questions and" in said
    assert EN.to_renew.format(web="/web") in said


async def test_without_an_email_it_says_to_add_one_first(talk: Conversation) -> None:
    assert EN.needs_email.format(web="/web") in await _asks(talk)


async def test_without_a_username_it_says_to_choose_one_first(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.has_email()
    await person.has_username(None)
    assert EN.needs_username in await _asks(talk)


async def test_saying_a_bill_was_paid_stays_an_entry(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    assert "200.000" in await _asks(talk, "sudah bayar listrik 200rb")


async def test_paket_can_still_name_a_waiting_amount(talk: Conversation) -> None:
    await talk.person.say("25rb")
    assert "25.000" in await _asks(talk)


@pytest.mark.parametrize("is_paying", [True, False])
async def test_help_names_it_only_while_plans_are_on(
    databases: Databases, tmp_path: Path, is_paying: bool
) -> None:
    async with talk_to_bot(databases, tmp_path, is_paying=is_paying) as conversation:
        await conversation.agree_and_set_up()
        assert (EN.help in await _asks(conversation, "/help")) is is_paying


def test_a_used_up_month_still_shows_the_questions_left_today() -> None:
    used_up: PlanJson = {
        "plan": "pribadi",
        "reason": "paid",
        "ends_on": "2027-01-31",
        "time_zone": "Asia/Jakarta",
        "questions": {"used": 300, "left": 0, "back_on": "2027-01-01"},
        "questions_today": {"used": 1, "left": 2, "back_on": "2026-12-29"},
        "receipts": {"used": 0, "left": 50, "back_on": "2027-01-01"},
        "frozen_on": "2027-02-04",
        "deleted_on": "2027-03-06",
        "is_proof_waiting": False,
        "free_month_ends_on": None,
        "is_test_user": False,
    }
    assert what_is_left(EN, used_up)[0] == EN.left_today.format(questions=2)


async def test_in_grace_it_names_the_graces_last_day_not_the_ended_one(talk: Conversation) -> None:
    today = datetime.now(UTC).astimezone(ZoneInfo(DEFAULT_TIME_ZONE)).date()
    ended = today - timedelta(days=2)
    await move_join_day(talk.databases, await talk.user_id(), PAST_THE_FREE_MONTH)
    await add_paid_period(talk.databases, await talk.user_id(), ended - timedelta(days=29), ended)
    said, day = await _asks(talk), written_day(ended.isoformat(), "en")
    grace_end = written_day((ended + GRACE).isoformat(), "en")
    frozen_on = written_day(unpaid_dates(ended).frozen_on.isoformat(), "en")
    assert said.startswith(EN.on_grace.format(grace_end=grace_end, frozen_on=frozen_on))
    assert UNTIL_A_DAY["en"].format(day=day) not in said


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_the_grace_line_never_calls_the_ended_day_a_day_to_use_it_until(language: Language) -> None:
    assert UNTIL_A_DAY[language] not in PLAN_LINES[language].on_grace


async def _is_past_the_extra_days(talk: Conversation) -> tuple[str, str]:
    """Nothing paid after a free month that ended 1 November: the day it froze, and the one to
    name for the deletion. The 30 days are over, so that is the first a warning today allows."""
    await move_join_day(talk.databases, await talk.user_id(), PAST_THE_FREE_MONTH)
    dates = unpaid_dates(last_day_of_month_from(PAST_THE_FREE_MONTH.date()))
    today = datetime.now(UTC).astimezone(ZoneInfo(DEFAULT_TIME_ZONE)).date()
    assert dates.deleted_on < today + NOTICE
    return dates.frozen_on.isoformat(), (today + NOTICE).isoformat()


async def test_frozen_for_not_paying_it_names_both_days_and_no_questions_left(
    talk: Conversation,
) -> None:
    frozen_on, deleted_on = (written_day(day, "en") for day in await _is_past_the_extra_days(talk))
    said = await _asks(talk)
    assert said.startswith(
        EN.on_unpaid.format(frozen_on=frozen_on, on_deletion_day=f" on {deleted_on}")
    )
    assert "questions" not in said


async def test_an_entry_while_frozen_for_not_paying_gets_the_frozen_reply(
    talk: Conversation,
) -> None:
    line = Frozen(*await _is_past_the_extra_days(talk)).line(InChat("en", "telegram"))
    assert await _asks(talk, "kopi 35rb") == line


async def test_while_a_proof_is_checked_it_never_says_the_account_is_frozen(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.has_sent_a_proof()
    await _is_past_the_extra_days(talk)
    said = await _asks(talk)
    assert said.startswith(EN.on_check)
    assert EN.left_today.format(questions=30) in said
    assert "has been frozen" not in await _asks(talk, "what happens when my plan ends?")
    assert "35.000" in await _asks(talk, "kopi 35rb")  # and it still records


async def test_an_approval_that_opened_the_account_leaves_nothing_to_press(
    talk: Conversation, person: PayingPerson
) -> None:
    await _is_past_the_extra_days(talk)
    await person.is_approved()
    last_day = (await person.newest()).last_day
    assert last_day is not None
    active_again = opened_text("en", last_day.isoformat())
    assert await _asks(talk) == f"{active_again}\n" + "\n".join(
        [EN.left_today.format(questions=30), EN.left_month.format(questions=300, receipts=100)]
    )
    assert await _asks(talk, "how do i renew my plan") == active_again


async def test_a_test_user_is_not_asked_to_go_on_or_renew(talk: Conversation) -> None:
    user_id = await talk.user_id()
    async with talk.databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(is_test_user=True)
        )
    said = f"{await _asks(talk)} {await _asks(talk, 'upgrade to pribadi')}"
    assert said.startswith(EN.on_test_user)
    assert "/web" not in said
