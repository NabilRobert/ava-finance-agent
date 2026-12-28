"""Bug hunt 161 on the chats: a quick word typed on Telegram or in the web's Ask box is
answered by code, as its button or chip is, also right after another quick question; a bare
amount still waits for its name across it; and a message with more in it than the word is
still an entry."""

from pathlib import Path

import pytest
from sqlalchemy import select

from ava.metadata.tables import request_routes

from ..conftest import Databases
from ..support.bot_conversation import talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.web_harness import Web, ava_http, web_for

PERSON_ID = 4242
TYPED_ON_TELEGRAM = ["bulan ini", "Bulan ini?", "per kategori？", "this month", "カテゴリ別"]


async def _routes(databases: Databases) -> list[str]:
    async with databases.owner.connect() as connection:
        rows = await connection.execute(select(request_routes.c.route))
    return [str(route) for (route,) in rows.all()]


@pytest.mark.parametrize("typed", TYPED_ON_TELEGRAM)
async def test_a_quick_word_typed_on_telegram_is_answered_by_code(
    databases: Databases, tmp_path: Path, typed: str
) -> None:
    async with talk_to_bot(databases, tmp_path) as chat:
        await chat.agree_and_set_up()
        await chat.person.say(typed)
    assert await _routes(databases) == ["plain_question"]


async def test_quick_words_typed_one_after_another_on_telegram_are_answered_by_code(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path) as chat:
        await chat.agree_and_set_up()
        for typed in ("bulan ini", "per kategori", "sisa?"):
            await chat.person.say(typed)
    assert await _routes(databases) == ["plain_question"] * 3


async def test_typed_on_telegram_reads_as_its_button_does(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path) as chat:
        await chat.agree_and_set_up()
        await chat.person.say("bulan ini?")
        typed = chat.seen()[-1]
        assert "quick:this_month" in last_buttons(chat.session)
        await chat.person.tap("quick:this_month")
        tapped = chat.seen()[-1]
    assert typed == tapped


async def test_a_bare_amount_on_telegram_still_waits_across_a_quick_word(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path) as chat:
        await chat.agree_and_set_up()
        await chat.person.say("25rb")
        await chat.person.say("bulan ini?")
        await chat.person.say("kopi")
        draft = chat.seen()[-1]
    assert "kopi" in draft and "Rp25.000" in draft


async def test_a_quick_word_with_an_amount_on_telegram_is_still_an_entry(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path) as chat:
        await chat.agree_and_set_up()
        await chat.person.say("bulan ini makan 25rb")
        draft = chat.seen()[-1]
    assert "bulan ini makan" in draft and "Rp25.000" in draft
    assert await _routes(databases) == []


async def _typed_in_web(web: Web, text: str) -> dict[str, object]:
    """What the web's Ask box does with a message (web/src/lib/chat.ts): a draft first,
    then, if it is no entry, the same text as a question."""
    draft = await web.browser.post(
        "/api/entries/drafts", json={"text": text}, headers=web.change_headers()
    )
    body: dict[str, object] = draft.json()
    if body["status"] == "not_an_entry":
        await web.browser.post(
            "/api/questions", json={"question": text}, headers=web.change_headers()
        )
    return body


@pytest.mark.parametrize("typed", ["Bulan ini", "sisa?", "by category？", "今月"])
async def test_a_quick_word_typed_in_the_webs_ask_box_is_answered_by_code(
    databases: Databases, tmp_path: Path, typed: str
) -> None:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as web:
        await web.sign_in(PERSON_ID)
        await _typed_in_web(web, typed)
    assert await _routes(databases) == ["plain_question"]


async def test_quick_words_typed_one_after_another_in_the_webs_ask_box_are_answered_by_code(
    databases: Databases, tmp_path: Path
) -> None:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as web:
        await web.sign_in(PERSON_ID)
        for typed in ("bulan ini", "per kategori", "sisa?"):
            await _typed_in_web(web, typed)
    assert await _routes(databases) == ["plain_question"] * 3


async def test_a_bare_amount_on_the_web_still_waits_across_a_quick_word(
    databases: Databases, tmp_path: Path
) -> None:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as web:
        await web.sign_in(PERSON_ID)
        waiting = await _typed_in_web(web, "25rb")
        await _typed_in_web(web, "per kategori?")
        named = await _typed_in_web(web, "kopi")
    assert waiting["status"] == "needs_name"
    assert (named["status"], named["draft_id"]) == ("draft", waiting["draft_id"])
    assert named["transaction_name"] == "kopi"
