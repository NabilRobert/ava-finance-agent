"""The first setup through the web back end (D43): offered after approval, answered or
skipped with one POST, and sent to the person's Telegram the moment the admin approves."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from aiogram import Bot
from aiogram.methods import SendMessage

from bot.lines_ja import JA
from web.messengers import telegram_setup_starter

from ..conftest import Databases
from ..support.fake_telegram import FAKE_TOKEN, FakeSession, last_buttons
from ..support.web_harness import Web, ava_http, web_for

PERSON_ID = 4242


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


async def _signed_in(web: Web) -> None:
    """Signs a newcomer in; accepting lets them in at once (D78)."""
    await web.sign_in(PERSON_ID)


async def test_accepting_on_the_web_sends_the_setup_on_telegram(web: Web) -> None:
    await _signed_in(web)
    assert PERSON_ID in {telegram_user_id for telegram_user_id, _language in web.setups_sent}


@pytest.mark.usefixtures("japanese_on")
async def test_the_setup_is_offered_until_it_is_answered(web: Web) -> None:
    await _signed_in(web)
    before = (await web.browser.get("/api/me")).json()
    answers = {
        "language": "ja",
        "home_currency": "JPY",
        "summary_at": "21:30",
        "is_summary_enabled": True,
        "time_zone": "JST",
    }
    saved = await web.browser.post("/api/setup", json=answers, headers=web.change_headers())
    after = (await web.browser.get("/api/me")).json()
    assert before["needs_setup"] is True
    assert saved.status_code == 200
    assert (after["needs_setup"], after["language"], after["home_currency"]) == (False, "ja", "JPY")


async def test_skipping_is_an_empty_answer(web: Web) -> None:
    await _signed_in(web)
    await web.browser.post("/api/setup", json={}, headers=web.change_headers())
    assert (await web.browser.get("/api/me")).json()["needs_setup"] is False


async def test_a_value_not_on_the_buttons_is_refused(web: Web) -> None:
    await _signed_in(web)
    response = await web.browser.post(
        "/api/setup", json={"time_zone": "PST"}, headers=web.change_headers()
    )
    assert response.status_code == 422


async def test_saving_the_setup_needs_the_csrf_token(web: Web) -> None:
    await _signed_in(web)
    assert (await web.browser.post("/api/setup", json={})).status_code == 403


@pytest.mark.usefixtures("japanese_on")
async def test_the_setup_message_is_the_bots_first_question_in_their_language() -> None:
    session = FakeSession()
    starter = telegram_setup_starter(Bot(FAKE_TOKEN, session=session))
    await starter(PERSON_ID, "ja")
    sent = session.sent[-1]
    assert isinstance(sent, SendMessage)
    assert (sent.chat_id, sent.text) == (PERSON_ID, JA.setup_language_question)
    assert last_buttons(session)[:3] == ["setup:en", "setup:id", "setup:ja"]
