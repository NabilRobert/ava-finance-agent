"""Someone who paid for a plan reads, before they confirm a deletion on WhatsApp, that the record
of it stays (D145). Someone who didn't reads the question as it always was."""

import pytest
from sqlalchemy import update

from ava.content.tables import users
from bot.language import Language
from bot.replies import LINES

from ..conftest import Databases
from ..support.plan_chats import PayingPerson
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk


@pytest.mark.usefixtures("japanese_on")
@pytest.mark.parametrize("language", ["id", "en", "ja"])
async def test_only_someone_who_paid_is_told_the_record_stays(
    databases: Databases, language: Language
) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with databases.owner.begin() as connection:
        spoken = update(users).where(users.c.user_id == user_id)
        await connection.execute(spoken.values(language=language, language_chosen=True))
    person, stays = PayingPerson(databases, user_id), LINES[language].delete_keeps_payments
    async with talk(databases.app, is_paying=True) as chat:
        before = (await chat.say(lid, "/delete"))[-1].split("\n")
        await person.is_approved()
        after = (await chat.say(lid, "/delete"))[-1].split("\n")
    assert before[0] == LINES[language].delete_question
    assert after == [*before[:2], stays, *before[2:]]
