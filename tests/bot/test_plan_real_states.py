"""Plan answers in states only Ava's own plan reading brings about (D160): paid days waiting
behind the free month, an account open past its extra days, a test user. Real rows, no plan
made up here."""

from collections.abc import AsyncGenerator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import update

from ava.content.tables import users
from ava.people.default_zone import DEFAULT_TIME_ZONE
from ava.plans.plan_on import last_day_of_month_from
from ava.plans.unpaid import unpaid_dates
from ava.plans.unpaid_decision import NOTICE
from bot.plan_answers import nothing_to_pay
from bot.plan_chat import opened_text
from bot.plan_lines import PLAN_LINES, written_day

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.plan_chats import PayingPerson
from ..support.plans import add_paid_period, move_join_day

EN = PLAN_LINES["en"]
PAST_THE_FREE_MONTH = datetime(2026, 10, 2, tzinfo=UTC)  # its free month ended 1 November
WHEN_IT_ENDS = "kapan paketku habis"
NOT_PAYING = "kalau tidak bayar gimana"


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


@pytest.fixture
async def person(talk: Conversation) -> PayingPerson:
    return PayingPerson(talk.databases, await talk.user_id())


async def _asks(talk: Conversation, text: str) -> str:
    before = len(talk.seen())
    await talk.person.say(text)
    return "\n".join(talk.seen()[before:])


def _today() -> date:
    """On the person's own clock, as Ava counts their days."""
    return datetime.now(UTC).astimezone(ZoneInfo(DEFAULT_TIME_ZONE)).date()


async def _last_paid_day(person: PayingPerson) -> str:
    last_day = (await person.newest()).last_day
    assert last_day is not None
    return last_day.isoformat()


@pytest.mark.parametrize("text", ["paket", WHEN_IT_ENDS])
async def test_paid_days_approved_in_the_free_month_are_never_called_free(
    talk: Conversation, person: PayingPerson, text: str
) -> None:
    await person.is_approved()
    said = await _asks(talk, text)
    assert written_day(await _last_paid_day(person), "en") in said
    assert "free until" not in said
    assert "free month" not in said


@pytest.mark.parametrize("is_cancelled", [False, True])
@pytest.mark.parametrize("text", ["paket", WHEN_IT_ENDS])
async def test_a_second_sign_up_never_turns_the_paid_days_into_free_ones(
    talk: Conversation, person: PayingPerson, text: str, is_cancelled: bool
) -> None:
    await person.is_on()
    last_paid_day = written_day(await _last_paid_day(person), "en")
    await (person.signs_up_and_cancels() if is_cancelled else person.signs_up())
    said = await _asks(talk, text)
    assert last_paid_day in said
    assert "free until" not in said
    assert "free month" not in said


async def test_after_a_cancelled_second_sign_up_the_check_answer_names_the_paid_days(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.is_on()
    paid = await person.newest()
    assert paid.first_day is not None and paid.last_day is not None
    await person.signs_up_and_cancels()
    said = await _asks(talk, "pembayaran dicek berapa lama")
    for day in (paid.first_day, paid.last_day):
        assert written_day(day.isoformat(), "en") in said


async def test_the_free_month_alone_ends_on_its_own_last_day(talk: Conversation) -> None:
    free_until = written_day(last_day_of_month_from(_today()).isoformat(), "en")
    assert (await _asks(talk, "paket")).startswith(EN.on_free_month.format(day=free_until))


@pytest.mark.parametrize("text", ["sudah bayar", WHEN_IT_ENDS])
async def test_an_account_opened_by_an_approval_names_its_paid_days_and_nothing_to_do(
    talk: Conversation, person: PayingPerson, text: str
) -> None:
    await move_join_day(talk.databases, await talk.user_id(), PAST_THE_FREE_MONTH)
    await person.is_approved()
    assert await _asks(talk, text) == opened_text("en", *await person.paid_days())


@pytest.mark.parametrize("is_past_the_end", [True, False])
async def test_an_approved_payment_is_never_said_to_wait_for_a_check(
    talk: Conversation, person: PayingPerson, is_past_the_end: bool
) -> None:
    if is_past_the_end:
        await move_join_day(talk.databases, await talk.user_id(), PAST_THE_FREE_MONTH)
    await person.is_approved()
    said = await _asks(talk, "pembayaran dicek berapa lama")
    assert said.startswith("Your payment is approved")
    assert written_day(await _last_paid_day(person), "en") in said


async def test_an_end_date_doubted_after_an_approval_names_the_last_paid_day(
    talk: Conversation, person: PayingPerson
) -> None:
    await move_join_day(talk.databases, await talk.user_id(), PAST_THE_FREE_MONTH)
    await person.is_approved()
    said = await _asks(talk, "tanggal berakhirnya salah")
    assert written_day(await _last_paid_day(person), "en") in said


async def test_in_the_extra_days_someone_who_paid_is_asked_to_renew(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.can_sign_up()
    user_id, ended = await talk.user_id(), _today() - timedelta(days=1)
    await move_join_day(talk.databases, user_id, PAST_THE_FREE_MONTH)
    await add_paid_period(talk.databases, user_id, ended - timedelta(days=29), ended)
    assert EN.to_renew.format(web="/web") in await _asks(talk, "paket")


async def test_while_the_proof_is_checked_the_end_asked_for_is_that_it_stays_open(
    talk: Conversation, person: PayingPerson
) -> None:
    await move_join_day(talk.databases, await talk.user_id(), PAST_THE_FREE_MONTH)
    await person.has_sent_a_proof()
    assert await _asks(talk, WHEN_IT_ENDS) == EN.on_check


async def test_not_paying_names_the_freeze_and_the_deletion_with_no_sign_up_open(
    talk: Conversation,
) -> None:
    dates = unpaid_dates(last_day_of_month_from(_today()))  # they joined today
    said = await _asks(talk, NOT_PAYING)
    assert written_day(dates.frozen_on.isoformat(), "en") in said
    assert written_day(dates.deleted_on.isoformat(), "en") in said


async def test_not_paying_after_a_proof_was_turned_down_names_the_moved_deletion_day(
    talk: Conversation, person: PayingPerson
) -> None:
    await move_join_day(talk.databases, await talk.user_id(), PAST_THE_FREE_MONTH)
    await person.is_rejected()
    moved = written_day((_today() + NOTICE).isoformat(), "en")
    assert moved in await _asks(talk, NOT_PAYING)


async def _becomes_a_test_user(talk: Conversation) -> None:
    user_id = await talk.user_id()
    async with talk.databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(is_test_user=True)
        )


async def test_a_test_user_asking_how_to_pay_has_nothing_to_pay(talk: Conversation) -> None:
    await _becomes_a_test_user(talk)
    assert await _asks(talk, "cara bayar paket") == nothing_to_pay("en")


async def test_a_test_user_with_a_sign_up_left_open_is_not_told_of_a_deletion(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    await _becomes_a_test_user(talk)
    assert (await _asks(talk, NOT_PAYING)).startswith("You're a test user")
