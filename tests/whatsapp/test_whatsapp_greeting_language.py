"""The web's "Chat on WhatsApp" greeting decides a newcomer's language (newcomer_guide.py:
greeting_language, bug 169): the page types "Hi Yosan" or "こんにちは Yosan", so the guide, the
agreement's summary, the setup questions and the new account are in the page's language.
Any other first message still gets the language it names, or Indonesian."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from ava.content.tables import users
from bot.language import Language
from whatsapp.gateway import IncomingMessage
from whatsapp.newcomer_guide import WEB_GREETINGS, greeting_language, looks_like_an_entry
from whatsapp.newcomer_lines import NEWCOMER_LINES
from whatsapp.sign_up_lines import SIGN_UP_LINES

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import connect_directly, ready_person
from ..support.whatsapp_talk import is_agreement, talk

LANGUAGES: list[Language] = ["id", "en", "ja"]


async def _language_of_the_one_account(databases: Databases) -> str | None:
    async with databases.owner.connect() as connection:
        return (await connection.execute(select(users.c.language))).scalar_one()


@pytest.mark.usefixtures("japanese_on")
@pytest.mark.parametrize("language", LANGUAGES)
async def test_the_webs_greeting_gets_the_guide_in_the_pages_language(
    databases: Databases, language: Language
) -> None:
    async with talk(databases.app) as chat:
        heard = await chat.say(new_lid(), WEB_GREETINGS[language])
    assert is_agreement(heard, language)
    assert heard[0].startswith(f"{NEWCOMER_LINES[language].intro}\n\n")  # not "not saved"


@pytest.mark.parametrize(
    ("typed", "language"),
    [
        ("hi yosan!", "en"),
        ("HI YOSAN.", "en"),
        ("Hi, Yosan", "en"),
        ("  Hi   Yosan  ", "en"),
        ("\uff28\uff49\u3000\uff39\uff4f\uff53\uff41\uff4e", "en"),  # "Hi Yosan", full width
        ("こんにちは、Yosan。", "ja"),
        ("こんにちは　yosan！", "ja"),
        ("halo yosan", "id"),
    ],
)
def test_small_edits_to_the_greeting_keep_its_language(typed: str, language: Language) -> None:
    assert greeting_language(typed) == language


@pytest.mark.parametrize("typed", ["hi", "Hi Yosan, kopi 35rb", "hello yosan", "yosan", None])
def test_any_other_message_is_no_greeting(typed: str | None) -> None:
    assert greeting_language(typed) is None


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_greeting_is_never_taken_for_an_entry(language: Language) -> None:
    greeting = IncomingMessage("id-1", "chat@lid", WEB_GREETINGS[language], datetime.now(UTC))
    assert not looks_like_an_entry(greeting)


async def test_another_greeting_after_a_summary_shows_it_again_in_the_new_language(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")  # an Indonesian summary
        heard = await chat.say(lid, WEB_GREETINGS["en"])
    assert is_agreement(heard, "en")  # the whole guide again, not the Indonesian reminder


async def test_setuju_after_the_english_greeting_opens_an_english_account(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, WEB_GREETINGS["en"])
        heard = await chat.say(lid, "setuju")  # the Indonesian word still accepts what was shown
    accepted = SIGN_UP_LINES["en"].accepted.partition("{version}")[0]
    assert heard[0].startswith(accepted)
    assert await _language_of_the_one_account(databases) == "en"


async def test_someone_with_an_account_who_sends_the_greeting_keeps_their_language(
    databases: Databases,
) -> None:
    lid = new_lid()
    user_id = await ready_person(databases.app, language="id")
    await connect_directly(databases.app, user_id, lid)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, WEB_GREETINGS["en"])
    assert not is_agreement(heard, "en")
    assert await _language_of_the_one_account(databases) == "id"
