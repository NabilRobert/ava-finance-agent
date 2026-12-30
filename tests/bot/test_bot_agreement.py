"""The agreement on Telegram (D35): shown first, nothing kept until Accept, deletion still works."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ava.agreement import CURRENT_VERSION
from ava.content.tables import users
from ava.people.approvals import TelegramPerson, register_telegram_user
from bot import agreement
from bot.agreement_points import FINGERPRINT_POINT, UNPAID_POINT
from bot.language import Language
from bot.layout import welcome
from bot.lines_en import EN

from ..conftest import Databases
from ..support.bot_conversation import PERSON_ID, Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons

TERMS_URL = "http://127.0.0.1:8080/terms"
TELEGRAM_LONGEST_MESSAGE = 4096  # characters; a longer one is refused by Telegram
SUMMARY_EN = agreement.SUMMARY["en"].format(version=CURRENT_VERSION, url=TERMS_URL)


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        yield conversation


async def _from_before_the_agreement(talk: Conversation) -> None:
    """Someone registered and approved before the agreement existed: no acceptance yet."""
    async with talk.databases.app.begin() as connection:
        person = TelegramPerson(PERSON_ID, "Tester", "tester")
        await register_telegram_user(connection, person, datetime.now(UTC))


async def test_start_shows_the_agreement_and_keeps_nothing(talk: Conversation) -> None:
    await talk.person.say("/start")
    assert talk.seen() == [SUMMARY_EN]
    assert last_buttons(talk.session) == [f"terms:yes:{CURRENT_VERSION}", "terms:no"]
    assert await talk.count(users) == 0
    assert talk.admin_saw() == []  # nobody to tell about until they accept


async def test_an_indonesian_telegram_gets_the_indonesian_summary(talk: Conversation) -> None:
    talk.person.user = talk.person.user.model_copy(update={"language_code": "id"})
    await talk.person.say("/start")
    assert talk.seen()[0].startswith("Sebelum mulai")


@pytest.mark.usefixtures("japanese_on")
async def test_a_japanese_telegram_gets_the_japanese_summary(talk: Conversation) -> None:
    talk.person.user = talk.person.user.model_copy(update={"language_code": "ja"})
    await talk.person.say("/start")
    assert talk.seen()[0].startswith("はじめる前に")


async def test_a_newcomer_who_declines_leaves_no_trace(talk: Conversation) -> None:
    await talk.person.say("/start")
    await talk.person.tap("terms:no")
    assert talk.seen()[-1] == agreement.DECLINED_NEWCOMER["en"]
    await talk.person.say("kopi 35rb")
    assert talk.seen()[-1] == SUMMARY_EN  # asked again, still nothing kept
    assert await talk.count(users) == 0


async def test_accepting_lets_the_newcomer_in_and_tells_the_admin_once(
    talk: Conversation,
) -> None:
    await talk.person.say("/start")
    await talk.person.tap(f"terms:yes:{CURRENT_VERSION}")
    assert talk.seen()[-2:] == [
        f"…\n\n{agreement.ACCEPTED['en'].format(version=CURRENT_VERSION)}",
        f"{EN.greeting}\n{EN.welcome}",
    ]
    assert talk.admin_saw() == [await talk.newcomer_notice()]


async def test_accepting_an_agreement_that_changed_shows_the_new_one(talk: Conversation) -> None:
    await talk.person.say("/start")
    await talk.person.tap(f"terms:yes:{CURRENT_VERSION + 1}")  # one this Ava never showed
    assert talk.seen()[-1] == SUMMARY_EN
    assert await talk.count(users) == 0


RENEWED_EN = agreement.summary_text("en", CURRENT_VERSION, TERMS_URL, is_renewal=True)


async def test_someone_from_before_must_accept_but_may_still_delete(talk: Conversation) -> None:
    await _from_before_the_agreement(talk)
    await talk.person.say("kopi 35rb")
    assert talk.seen()[-1] == RENEWED_EN
    await talk.person.tap("terms:no")
    assert talk.seen()[-1] == agreement.DECLINED_USER["en"]
    await talk.person.say("/delete")
    assert talk.seen()[-1].startswith(EN.delete_question)
    await talk.person.tap("delete:yes")
    assert talk.seen()[-1].startswith("Yosan stopped using your data.")


async def test_someone_from_before_who_accepts_is_welcomed_back(talk: Conversation) -> None:
    await _from_before_the_agreement(talk)
    await talk.person.say("/start")
    await talk.person.tap(f"terms:yes:{CURRENT_VERSION}")
    assert talk.seen()[-1] == welcome(EN).as_kwargs()["text"]
    assert talk.admin_saw() == []  # not a newcomer


async def test_without_an_operator_the_bot_says_it_isn_t_ready(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path, operator=(None, None)) as talk:
        await talk.person.say("/start")
        assert talk.seen() == [agreement.UNAVAILABLE["en"]]
        assert await talk.count(users) == 0


async def test_a_forged_accept_button_is_ignored(talk: Conversation) -> None:
    await talk.person.say("/start")
    await talk.person.tap("terms:yes:not-a-number")
    assert talk.seen() == [SUMMARY_EN]
    assert await talk.count(users) == 0


@pytest.mark.parametrize("payload", ["join_" + "A" * 59, "join_a:b"])
async def test_a_malformed_invite_is_refused_politely(talk: Conversation, payload: str) -> None:
    # Telegram passes any 64 of [A-Za-z0-9_-]; ":" can come from a typed "/start".
    await talk.person.say(f"/start {payload}")
    assert talk.seen() == [EN.invite_invalid]


def test_a_correction_shows_the_note_of_the_version_before_it() -> None:
    # v6 is a correction (D49) with no note of its own; someone owing v5 reads v5's.
    assert agreement.newest_change(6, "en") == agreement.CHANGES[5]["en"]
    assert agreement.newest_change(5, "id") == agreement.CHANGES[5]["id"]


async def test_someone_already_in_is_told_what_the_new_version_changed(
    talk: Conversation,
) -> None:
    await _from_before_the_agreement(talk)
    await talk.person.say("kopi 35rb")
    shown = talk.seen()[-1]
    assert shown.startswith(f"Yosan's terms have changed (version {CURRENT_VERSION})")
    change = agreement.newest_change(CURRENT_VERSION, "en")
    assert change is not None and change in shown
    assert "• Yosan keeps the entries you save" in shown  # the points still follow


def test_every_language_s_summary_tells_of_the_operator_s_fixes() -> None:
    for language, words in (("id", "memperbaikinya"), ("en", "may fix it"), ("ja", "修正")):
        assert words in agreement.SUMMARY[language]
        assert language in agreement.CHANGES[4]


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_the_summary_says_what_happens_to_an_unpaid_account(language: Language) -> None:
    summary = agreement.SUMMARY[language]
    assert UNPAID_POINT[language] in summary and FINGERPRINT_POINT[language] in summary


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_a_renewed_summary_fits_in_one_telegram_message(language: Language) -> None:
    text = agreement.summary_text(language, CURRENT_VERSION, TERMS_URL, is_renewal=True)
    assert len(text) <= TELEGRAM_LONGEST_MESSAGE


def test_every_language_says_the_operator_sees_the_username() -> None:
    for language in ("id", "en", "ja"):
        assert "@" in agreement.SUMMARY[language]
        assert "@" in agreement.CHANGES[5][language]


def test_the_bot_s_summary_and_welcome_say_not_to_send_secrets() -> None:
    assert "PIN" in agreement.SUMMARY["id"] and "PIN" in agreement.SUMMARY["en"]
    assert "PINs" in EN.welcome
