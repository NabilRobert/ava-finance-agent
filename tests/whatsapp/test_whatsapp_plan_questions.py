"""Plan questions on WhatsApp (D147): the approved answer for each topic and state, read by
code. WhatsApp names prices from the catalog, but never bank details: those are on the
Paket page."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest

from bot.plan_lines import PLAN_LINES

from ..conftest import Databases
from ..support.ava_client import OPERATOR_CONTACT
from ..support.payments import FAKE_NAME, FAKE_NUMBER
from ..support.plan_answer_lines import case_line, opening, pointer
from ..support.plan_chats import PayingPerson
from ..support.plans import move_join_day
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import Talk, talk

ID = PLAN_LINES["id"]
WEB = "web"
PAST_THE_FREE_MONTH = datetime(2026, 10, 2, tzinfo=UTC)  # its free month ended 1 November
LENGTHS = "1, 3, 6 atau 12"


@pytest.fixture
async def chat(databases: Databases) -> AsyncGenerator[Talk]:
    async with talk(databases.app, is_paying=True) as opened:
        yield opened


async def _person(databases: Databases) -> tuple[PayingPerson, str]:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    return PayingPerson(databases, user_id), lid


async def _asks(chat: Talk, lid: str, text: str) -> str:
    return "\n".join(await chat.say(lid, text))


async def test_a_price_question_names_pribadi_its_lengths_and_one_pointer(
    databases: Databases, chat: Talk
) -> None:
    _, lid = await _person(databases)
    said = await _asks(chat, lid, "brp harga paket")
    assert opening("id", "price/per_length") + "Rp40.000 sebulan" in said
    assert LENGTHS in said
    assert pointer("id", "price") in said


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("harga paket 3 bulan", "Pribadi 3 bulan: Rp120.000 (Rp40.000 sebulan)."),
        ("harga paket setahun", "Pribadi 12 bulan: Rp480.000 (Rp40.000 sebulan)."),
        (
            "harga paket 5 bulan",
            case_line("id", "price/not_sold").format(months=5, lengths=LENGTHS, monthly="Rp40.000"),
        ),
    ],
)
async def test_a_price_for_a_length_is_the_catalogs_or_says_the_lengths_sold(
    databases: Databases, chat: Talk, text: str, expected: str
) -> None:
    _, lid = await _person(databases)
    said = await _asks(chat, lid, text)
    assert expected in said
    assert pointer("id", "price") not in said  # a length asked is no general question


@pytest.mark.parametrize("text", ["cara bayar paket", "nomor rekening yosan"])
async def test_how_to_pay_points_to_the_paket_page_and_never_gives_bank_details(
    databases: Databases, chat: Talk, text: str
) -> None:
    _, lid = await _person(databases)
    said = await _asks(chat, lid, text)
    assert opening("id", "how_to_pay/where") in said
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
    said = await _asks(chat, lid, "bukti transfer udah masuk belum")
    assert opening("id", "payment_check/how_long", "free_month") in said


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
    assert opening("id", "money_back/how") in said
    assert "paling lambat 7 hari kerja" in said
    assert OPERATOR_CONTACT in said


async def test_paid_days_after_the_free_month_are_never_called_free_or_unpaid(
    databases: Databases, chat: Talk
) -> None:
    """The last day Ava names counts them (D160)."""
    person, lid = await _person(databases)
    await person.is_on()
    assert ID.on_paid.partition("{day}")[0] in await _asks(chat, lid, "paket")
    said = await _asks(chat, lid, "berhenti langganan dong")
    assert opening("id", "stop/cancel", "paid") in said


async def test_stopping_a_paid_plan_says_it_ends_by_itself(
    databases: Databases, chat: Talk
) -> None:
    person, lid = await _person(databases)
    await move_join_day(databases, person.payer.user_id, PAST_THE_FREE_MONTH)
    await person.is_on()
    said = await _asks(chat, lid, "berhenti langganan dong")
    assert opening("id", "stop/cancel", "paid") in said


async def test_a_question_about_renewing_is_answered_and_signs_nobody_up(
    databases: Databases, chat: Talk
) -> None:
    # "perpanjang paket 3 bulan" signs up here (D148); a question about it is answered.
    person, lid = await _person(databases)
    await person.is_on()
    said = await _asks(chat, lid, "kapan boleh perpanjang paket")
    assert case_line("id", "renew/how_early") in said
    assert "Balas *ya*" not in said


async def test_a_short_payment_asked_about_is_answered_and_drafts_nothing(
    databases: Databases, chat: Talk
) -> None:
    person, lid = await _person(databases)
    await person.is_on()
    said = await _asks(chat, lid, "transfer kurang 10rb gimana")  # a draft of 10.000 (bug 202)
    assert opening("id", "payment_problem/wrong_amount") in said
    assert "Balas *ya*" not in said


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
    assert opening("id", "stop/cancel", "proof_sent") in said
    assert case_line("id", "stop/cancel") not in said


async def test_the_plan_named_alone_gets_the_numbered_menu(
    databases: Databases, chat: Talk
) -> None:
    _, lid = await _person(databases)
    said = await _asks(chat, lid, "paket yosan")
    assert "1. Harga" in said
    assert "8. Tanya pengelola" in said


async def test_asking_about_a_pause_while_not_frozen_says_it_isnt(
    databases: Databases, chat: Talk
) -> None:
    # A frozen person is answered by the freeze line before any plan answer (D102).
    _, lid = await _person(databases)
    assert opening("id", "paused/paid_while_paused") in await _asks(chat, lid, "akun dibekukan")
