"""On WhatsApp, the message right after a plan answer (D147): a number or label from the
menu, a follow-up with a length (R22) or thanks, each counted per topic with no text; and
any other message in between ends it, so a number is an amount again."""

from collections.abc import AsyncGenerator

import pytest
from sqlalchemy import func, select

from ava.content.plan_tables import plan_question_counts
from ava.parsing.plan_words import PLAN_WORDS
from bot.plan_answers import texts_for
from bot.plan_lines import PLAN_LINES

from ..conftest import Databases
from ..support.plan_answer_lines import opening
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import Talk, talk

THANKS = texts_for("id").chat.thanks.format(plan_word=PLAN_WORDS["id"][0])
SIX_MONTHS = "Pribadi 6 bulan: Rp240.000 (Rp40.000 sebulan)."


@pytest.fixture
async def chat(databases: Databases) -> AsyncGenerator[Talk]:
    async with talk(databases.app, is_paying=True) as opened:
        yield opened


@pytest.fixture
async def lid(databases: Databases) -> str:
    _, chat_id = await connected_person(databases.app, telegram_user_id=None)
    return chat_id


async def _asks(chat: Talk, lid: str, text: str) -> str:
    return "\n".join(await chat.say(lid, text))


async def _counts(databases: Databases) -> set[tuple[str, str]]:
    query = select(plan_question_counts.c.topic, plan_question_counts.c.outcome)
    async with databases.app.connect() as connection:
        return {(row.topic, row.outcome) for row in await connection.execute(query)}


async def _times_answered(databases: Databases, topic: str) -> int:
    query = select(func.sum(plan_question_counts.c.count)).where(
        plan_question_counts.c.topic == topic, plan_question_counts.c.outcome == "answered"
    )
    async with databases.app.connect() as connection:
        return int(await connection.scalar(query) or 0)


async def test_a_length_right_after_the_price_gets_that_lengths_price(chat: Talk, lid: str) -> None:
    await _asks(chat, lid, "brp harga paket")
    assert SIX_MONTHS in await _asks(chat, lid, "kalau 6 bulan?")


async def test_sudah_bayar_is_a_plan_answer_too_followed_up_and_counted(
    databases: Databases, chat: Talk, lid: str
) -> None:
    before = await _times_answered(databases, "payment_check")
    await _asks(chat, lid, "sudah bayar")
    assert await _times_answered(databases, "payment_check") == before + 1
    assert THANKS in await _asks(chat, lid, "makasih")


async def test_another_message_in_between_ends_the_follow_up(chat: Talk, lid: str) -> None:
    await _asks(chat, lid, "brp harga paket")
    await _asks(chat, lid, "halo")
    assert SIX_MONTHS not in await _asks(chat, lid, "kalau 6 bulan?")


async def test_a_number_right_after_the_menu_picks_its_topic(chat: Talk, lid: str) -> None:
    await _asks(chat, lid, "paket yosan")
    assert opening("id", "how_to_pay/where") in await _asks(chat, lid, "4")


async def test_a_number_with_no_menu_before_it_is_no_pick(chat: Talk, lid: str) -> None:
    assert opening("id", "how_to_pay/where") not in await _asks(chat, lid, "4")


async def test_picking_sign_up_from_the_menu_starts_it_here(chat: Talk, lid: str) -> None:
    await _asks(chat, lid, "paket yosan")
    said = await _asks(chat, lid, "2")
    assert PLAN_LINES["id"].needs_email.format(web="web") in said  # sign-up's first step (D148)


async def test_thanks_after_a_plan_answer_gets_the_one_line(chat: Talk, lid: str) -> None:
    await _asks(chat, lid, "brp harga paket")
    assert THANKS in await _asks(chat, lid, "makasih kak")


async def test_thanks_while_a_draft_waits_is_no_plan_thanks(chat: Talk, lid: str) -> None:
    await _asks(chat, lid, "kopi 20rb")
    await _asks(chat, lid, "brp harga paket")
    assert THANKS not in await _asks(chat, lid, "makasih kak")


async def test_each_answer_and_pick_is_counted_by_topic_with_no_text(
    databases: Databases, chat: Talk, lid: str
) -> None:
    await _asks(chat, lid, "brp harga paket")
    await _asks(chat, lid, "paket yosan")
    await _asks(chat, lid, "4")
    assert await _counts(databases) == {
        ("price", "answered"),
        ("menu", "answered"),
        ("how_to_pay", "picked"),
    }
