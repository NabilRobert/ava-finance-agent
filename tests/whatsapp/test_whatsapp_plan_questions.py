"""Plan questions on WhatsApp (D147): one answer per topic and state, read by code. WhatsApp
names prices from the catalog, but never bank details: those are on the Paket page."""

from collections.abc import AsyncGenerator

import pytest

from bot.plan_lines import PLAN_LINES
from bot.plan_question_lines import PLAN_QUESTION_LINES

from ..conftest import Databases
from ..support.ava_client import OPERATOR_CONTACT
from ..support.payments import FAKE_NAME, FAKE_NUMBER
from ..support.plan_chats import PayingPerson
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import Talk, talk

ID, ASKED = PLAN_LINES["id"], PLAN_QUESTION_LINES["id"]
WEB = "web"


@pytest.fixture
async def chat(databases: Databases) -> AsyncGenerator[Talk]:
    async with talk(databases.app, is_paying=True) as opened:
        yield opened


async def _person(databases: Databases) -> tuple[PayingPerson, str]:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    return PayingPerson(databases, user_id), lid


async def _asks(chat: Talk, lid: str, text: str) -> str:
    return "\n".join(await chat.say(lid, text))


async def test_a_price_question_names_pribadi_and_its_lengths(
    databases: Databases, chat: Talk
) -> None:
    _, lid = await _person(databases)
    expected = ASKED.prices.format(monthly="Rp40.000", lengths="1, 3, 6 atau 12")
    assert expected in await _asks(chat, lid, "brp harga paket")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("harga paket 3 bulan", ASKED.price_for.format(months=3, amount="Rp120.000")),
        ("harga paket setahun", ASKED.price_for.format(months=12, amount="Rp480.000")),
        (
            "harga paket 5 bulan",
            ASKED.not_sold.format(months=5, lengths="1, 3, 6 atau 12", monthly="Rp40.000"),
        ),
    ],
)
async def test_a_price_for_a_length_is_the_catalogs_or_says_the_lengths_sold(
    databases: Databases, chat: Talk, text: str, expected: str
) -> None:
    _, lid = await _person(databases)
    assert expected in await _asks(chat, lid, text)


@pytest.mark.parametrize("text", ["cara bayar paket", "nomor rekening yosan"])
async def test_how_to_pay_points_to_the_paket_page_and_never_gives_bank_details(
    databases: Databases, chat: Talk, text: str
) -> None:
    _, lid = await _person(databases)
    said = await _asks(chat, lid, text)
    assert ASKED.how_to_pay.format(web=WEB) in said
    assert FAKE_NUMBER not in said
    assert FAKE_NAME not in said


async def test_with_a_request_open_paying_says_its_next_step(
    databases: Databases, chat: Talk
) -> None:
    person, lid = await _person(databases)
    await person.signs_up()
    said = await _asks(chat, lid, "cara bayar paket")
    assert ID.to_pay.format(months=1, amount="Rp40.000", web=WEB) in said
    assert FAKE_NUMBER not in said


async def test_asking_about_the_check_with_nothing_sent_says_so(
    databases: Databases, chat: Talk
) -> None:
    _, lid = await _person(databases)
    assert ASKED.nothing_to_check in await _asks(chat, lid, "bukti transfer udah masuk belum")


async def test_asking_for_the_code_once_approved_gives_the_code(
    databases: Databases, chat: Talk
) -> None:
    person, lid = await _person(databases)
    code = await person.is_approved()
    assert f"PAKET {code}" in await _asks(chat, lid, "kode paket saya")


async def test_money_back_gives_the_days_and_the_operators_contact(
    databases: Databases, chat: Talk
) -> None:
    _, lid = await _person(databases)
    said = await _asks(chat, lid, "minta refund dong")
    assert ASKED.money_back.format(days=7) in said
    assert ASKED.contact.format(contact=OPERATOR_CONTACT) in said


async def test_stopping_a_paid_plan_says_it_ends_by_itself(
    databases: Databases, chat: Talk
) -> None:
    person, lid = await _person(databases)
    await person.is_on()
    said = await _asks(chat, lid, "berhenti langganan dong")
    assert ASKED.stop_paid.partition("{day}")[0] in said


async def test_renewing_while_paid_with_a_length_is_asked_not_drafted(
    databases: Databases, chat: Talk
) -> None:
    person, lid = await _person(databases)
    await person.is_on()
    said = await _asks(chat, lid, "perpanjang paket 3 bulan")
    assert ID.to_renew.format(web=WEB) in said
    assert "Rp3" not in said


async def test_while_plans_are_off_a_plan_question_gets_no_plan_answer(
    databases: Databases,
) -> None:
    async with talk(databases.app, is_paying=False) as chat:
        _, lid = await _person(databases)
        said = await _asks(chat, lid, "brp harga paket")
    assert "Rp40.000" not in said


async def test_stopping_with_a_proof_sent_says_the_sign_up_can_still_be_cancelled(
    databases: Databases, chat: Talk
) -> None:
    person, lid = await _person(databases)
    await person.has_sent_a_proof()
    said = await _asks(chat, lid, "berhenti langganan dong")
    assert ASKED.stop_waiting.format(web=WEB) in said
    assert ASKED.stop_gratis not in said
