""" "sudah bayar" on WhatsApp (D160): where the payment stands, for each state it can be in,
read by code. Yosan can't write first there, so this is how someone who paid finds out."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest

from bot.plan_lines import PLAN_LINES, written_day
from whatsapp.paid_state import says_it_is_paid
from whatsapp.plan_sign_up_lines import PLAN_SIGN_UP_LINES

from ..conftest import Databases
from ..support.plan_answer_lines import opening
from ..support.plan_chats import REASON, PayingPerson
from ..support.plans import move_join_day
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_plan import PAID, PlanTalk
from ..support.whatsapp_talk import talk

ID = PLAN_LINES["id"]
PAST_THE_FREE_MONTH = datetime(2026, 10, 2, tzinfo=UTC)  # its free month ended 1 November
SIGN_UP = PLAN_SIGN_UP_LINES["id"]
WHERE = "payment_check/how_long"


@pytest.fixture
async def plan(databases: Databases) -> AsyncGenerator[PlanTalk]:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, is_paying=True) as chat:
        yield PlanTalk(chat, lid, PayingPerson(databases, user_id))


@pytest.mark.parametrize(
    "text",
    [
        "sudah bayar", "udah bayar kak", "udah tf", "sudah transfer", "sudah dibayar", "lunas",
        "Sudah bayar?", "sudah bayar paket", "already paid", "i've paid",
    ],
)  # fmt: skip
def test_payment_words_that_say_it_is_done_ask_where_it_stands(text: str) -> None:
    assert says_it_is_paid(text)


@pytest.mark.parametrize(
    "text",
    [
        "bayar",
        "pembayaran",
        "sudah",
        "sudah bayar listrik 200rb",
        "sudah bayar 40rb",
        "sudah makan",
    ],
)
def test_a_question_an_amount_or_a_thing_is_read_as_before(text: str) -> None:
    assert not says_it_is_paid(text)


async def test_with_no_proof_sent_it_asks_for_the_photo(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    assert (await plan.say("sudah bayar"))[-1] == ID.send_photo


async def test_a_proof_sent_is_still_being_checked(plan: PlanTalk) -> None:
    await plan.person.has_sent_a_proof()
    assert (await plan.say("udah tf"))[-1] == ID.checking
    assert await plan.person.state() == "proof_sent"  # saying it approves nothing


async def test_a_rejected_proof_says_why(plan: PlanTalk) -> None:
    await plan.person.is_rejected()
    await plan.say("bantuan")  # the notice of it comes with this reply
    assert REASON in (await plan.say("sudah bayar"))[-1]


async def test_paid_days_after_the_free_month_say_when_they_begin_and_end(plan: PlanTalk) -> None:
    await plan.person.is_on()
    paid = await plan.person.newest()
    assert paid.first_day is not None and paid.last_day is not None
    said = (await plan.say("sudah bayar"))[-1]
    first, last = (written_day(day.isoformat(), "id") for day in (paid.first_day, paid.last_day))
    assert f"berjalan dari {first} sampai {last}" in said


async def test_a_plan_that_is_on_says_until_which_day(plan: PlanTalk, databases: Databases) -> None:
    await move_join_day(databases, plan.person.payer.user_id, PAST_THE_FREE_MONTH)
    await plan.person.is_on()
    said = (await plan.say("sudah bayar"))[-1]
    assert opening("id", WHERE, "paid") in said
    assert "aktif sampai" in said


async def test_with_nothing_to_check_it_says_so_and_never_asks_the_model(plan: PlanTalk) -> None:
    """Just joined and nothing paid: their own free month (D160)."""
    said = "\n".join(await plan.say("sudah dibayar"))
    assert opening("id", WHERE, "free_month") in said


async def test_after_a_proof_someone_without_telegram_is_told_to_ask(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    said = await plan.photo(PAID)
    assert said[-1] == SIGN_UP.ask_when_paid
    assert "“sudah bayar”" in said[-1]


async def test_someone_with_telegram_hears_there_so_is_not_told_to_ask(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app, is_paying=True) as chat:
        plan = PlanTalk(chat, lid, PayingPerson(databases, user_id))
        await plan.person.signs_up()
        assert SIGN_UP.ask_when_paid not in await plan.photo(PAID)


async def test_with_an_amount_it_stays_an_entry(plan: PlanTalk) -> None:
    await plan.person.has_sent_a_proof()
    assert "200.000" in (await plan.say("sudah bayar listrik 200rb"))[-1]
