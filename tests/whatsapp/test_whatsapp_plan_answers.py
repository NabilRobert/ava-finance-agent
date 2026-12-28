"""What WhatsApp answers when a code or a proof isn't simply taken (D133, D134). Telegram takes
neither (D140), so this chat is the only one that says these."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest

from ava.api import payments
from ava.limits.rate_limits import HourlyLimit
from ava.payments import proofs
from bot.plan_lines import PLAN_LINES, approved_lines, rejected_text

from ..conftest import Databases
from ..support.payments import FAKE_NAME, FAKE_NUMBER, add_payer, approved
from ..support.plan_chats import REASON, PayingPerson, another_code
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_plan import PAID, PlanTalk
from ..support.whatsapp_talk import talk

ID = PLAN_LINES["id"]


@pytest.fixture
async def plan(databases: Databases) -> AsyncGenerator[PlanTalk]:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app, is_paying=True) as chat:
        yield PlanTalk(chat, lid, PayingPerson(databases, user_id))


async def test_a_code_sent_twice_says_the_plan_is_already_on(plan: PlanTalk) -> None:
    code = await plan.person.is_approved()
    await plan.say(f"PAKET {code}")
    [said] = await plan.say(f"PAKET {code}")
    assert said.startswith(ID.already_active.partition("{day}")[0])


async def test_someone_elses_code_switches_nothing_on(plan: PlanTalk) -> None:
    other = await add_payer(plan.person.databases)
    theirs = (await approved(plan.person.databases, other, datetime.now(UTC))).code
    assert await plan.say(f"PAKET {theirs}") == [ID.no_code]


async def test_too_many_codes_are_stopped_with_another_way_in(
    plan: PlanTalk, monkeypatch: pytest.MonkeyPatch
) -> None:
    # One try, as the chat paces its replies: ten would take minutes.
    monkeypatch.setattr(payments, "CODE_LIMIT", HourlyLimit(1, "plan code"))
    wrong = another_code(await plan.person.is_approved())
    await plan.say(f"PAKET {wrong}")
    assert await plan.say(f"PAKET {wrong}") == [ID.too_many_codes.format(web="web")]


async def test_numbers_that_arent_the_code_stay_amounts(plan: PlanTalk) -> None:
    number = another_code(await plan.person.is_approved())
    assert ID.wrong_code not in await plan.say(number)
    assert "15.000" in (await plan.say("paket 15000"))[-1]


async def test_codes_and_payment_words_are_kept_nowhere(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    for text in (PAID, "paket", "PAKET 12345"):
        await plan.say(text)
    assert await plan.person.kept_texts() == 0


async def test_a_fourth_photo_is_said_not_to_be_kept(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    said = [await plan.photo(PAID) for _ in range(4)]
    assert said[-1] == [ID.too_many_proofs]
    assert await plan.person.proofs() == 3


async def test_past_the_days_room_a_proof_waits_for_tomorrow(
    plan: PlanTalk, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proofs, "PROOF_BYTES_PER_DAY", 0)
    await plan.person.signs_up()
    assert await plan.photo(PAID) == [ID.no_room_for_proofs]


async def test_a_photo_that_cannot_be_read_says_what_to_send(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    assert await plan.photo(PAID, content=b"not a picture") == [ID.proof_unusable.format(web="web")]


async def test_a_rejection_gives_the_reason_and_takes_a_new_proof(plan: PlanTalk) -> None:
    await plan.person.is_rejected()
    assert rejected_text("id", REASON) in await plan.say("paket")
    assert await plan.photo(PAID) == [ID.proof_kept]
    assert await plan.person.state() == "proof_sent"


async def test_a_proof_for_an_approved_payment_shows_the_code_instead(plan: PlanTalk) -> None:
    code = await plan.person.is_approved()
    assert f"PAKET {code}" in await plan.photo(PAID)
    assert await plan.person.state() == "approved"


async def test_an_approval_while_the_question_stood_shows_the_code(plan: PlanTalk) -> None:
    request = await plan.person.signs_up()
    await plan.photo()
    await plan.person.is_approved_after(request)
    assert ID.approved in await plan.say("ya")


async def test_a_waiting_payment_says_the_amount_and_never_the_account(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    said = "\n".join(await plan.say("paket"))
    assert "Rp40.000" in said and "“web”" in said
    assert FAKE_NUMBER not in said and FAKE_NAME not in said


def test_an_approval_says_the_plan_runs_without_the_code_and_until_when() -> None:
    assert approved_lines("en", "48213", "2027-04-10", "2027-05-09")[1:] == [
        "PAKET 48213",
        "Even without it, your plan runs by itself from 10 April 2027 to 9 May 2027.",
    ]
