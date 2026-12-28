"""A plan on WhatsApp (D133, D134): the code, "paket", and the photo of a proof, with typed
answers to "is this the proof?". Telegram takes no payment (D140)."""

from collections.abc import AsyncGenerator

import pytest

from bot.lines_id import ID as BOT_ID
from bot.plan_lines import PLAN_LINES
from whatsapp import plan_state

from ..conftest import Databases
from ..support.plan_chats import PayingPerson, another_code
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_plan import PAID, PlanTalk
from ..support.whatsapp_talk import talk

ID = PLAN_LINES["id"]
ACTIVE = ID.active.partition("{day}")[0]
QUESTION = f"{ID.proof_question}\n{ID.proof_answer}"


@pytest.fixture
async def plan(databases: Databases) -> AsyncGenerator[PlanTalk]:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app, is_paying=True) as chat:
        yield PlanTalk(chat, lid, PayingPerson(databases, user_id))


@pytest.mark.parametrize("shape", ["PAKET {}", "paket{}", "{}"])
async def test_their_code_switches_the_plan_on(plan: PlanTalk, shape: str) -> None:
    code = await plan.person.is_approved()
    [said] = await plan.say(shape.format(code))
    assert said.startswith(ACTIVE)
    assert await plan.person.state() == "active"


async def test_a_wrong_code_says_how_to_see_theirs(plan: PlanTalk) -> None:
    code = await plan.person.is_approved()
    assert (await plan.say(f"PAKET {another_code(code)}"))[-1] == ID.wrong_code


async def test_a_code_is_never_the_name_an_amount_waits_for(plan: PlanTalk) -> None:
    code = await plan.person.is_approved()
    await plan.say("25rb")
    assert (await plan.say(f"PAKET {code}"))[0].startswith(ACTIVE)


async def test_paket_shows_the_code_in_a_message_of_its_own(plan: PlanTalk) -> None:
    code = await plan.person.is_approved()
    assert f"PAKET {code}" in await plan.say("paket")


async def test_payment_words_alone_make_the_photo_the_proof(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    assert await plan.photo(PAID) == [ID.proof_kept]
    assert await plan.person.state() == "proof_sent"


@pytest.mark.parametrize("caption", ["", "paid", "sudah bayar listrik 200rb"])
async def test_any_doubt_asks_and_ya_keeps_it(plan: PlanTalk, caption: str) -> None:
    await plan.person.signs_up()
    assert await plan.photo(caption) == [QUESTION]
    assert await plan.say("ya") == [ID.proof_kept]


@pytest.mark.parametrize("answer", ["bukan", "batal", "Tidak!"])
async def test_no_makes_it_the_receipt_its_caption_says(plan: PlanTalk, answer: str) -> None:
    await plan.person.signs_up()
    await plan.photo("sudah bayar listrik 200rb")
    [card] = await plan.say(answer)
    assert "200.000" in card
    assert await plan.person.proofs() == 0


async def test_no_without_a_caption_asks_what_it_was(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    await plan.photo()
    assert await plan.say("bukan") == [BOT_ID.photo_needs_caption]


async def test_another_message_closes_the_question(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    await plan.photo()
    await plan.say("kopi 35rb")
    await plan.say("ya")  # saves the coffee
    assert await plan.person.proofs() == 0


async def test_photos_sent_together_are_one_proof_with_one_answer(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    said = [await plan.photo(PAID), await plan.photo(), await plan.photo()]
    assert said == [[ID.proof_kept], [], []]
    assert await plan.person.proofs() == 3


async def test_photos_sent_together_without_words_are_asked_about_once(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    assert [await plan.photo(), await plan.photo()] == [[QUESTION], []]
    assert await plan.say("ya") == [ID.proof_kept]
    fetched = [each for each in plan.chat.waha.requests if "/api/files/" in each.url.path]
    assert len(fetched) == 2  # both photos; the fake WAHA holds one picture for them


async def test_a_photo_sent_later_is_not_of_the_same_album(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    await plan.photo(PAID)
    later = await plan.photo(later=plan_state.ALBUM_SECONDS + 5)
    assert later == [BOT_ID.photo_needs_caption]
    assert await plan.person.proofs() == 1


async def test_a_photo_waha_cannot_give_is_said_and_can_be_sent_again(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    url, plan.chat.waha.file_url = plan.chat.waha.file_url, "http://elsewhere.test/x"
    assert await plan.photo(PAID) == [ID.proof_failed.format(web="web")]
    plan.chat.waha.file_url = url
    assert await plan.photo(PAID) == [ID.proof_kept]


async def test_with_no_request_open_a_photo_is_as_before(plan: PlanTalk) -> None:
    assert await plan.photo() == [BOT_ID.photo_needs_caption]
    [card] = await plan.photo("sudah bayar listrik 200rb")
    assert "200.000" in card


async def test_saying_a_bill_was_paid_stays_an_entry(plan: PlanTalk) -> None:
    await plan.person.signs_up()
    [card] = await plan.say("sudah bayar listrik 200rb")
    assert "200.000" in card
    assert await plan.say(PAID) == [ID.send_photo]


async def test_help_names_paket_while_plans_are_on(plan: PlanTalk) -> None:
    assert "*paket*" in (await plan.say("bantuan"))[-1]


async def test_while_plans_are_off_nothing_about_plans_shows(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        assert "*paket*" not in (await chat.say(lid, "bantuan"))[-1]
        assert "12.345" in (await chat.say(lid, "PAKET 12345"))[-1]
