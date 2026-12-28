"""No summary while the first setup is answered (bug 155). An account opened the day before
is owed yesterday's summary, as one opened just before midnight is a few seconds later; the
setup's last answer still ends with the welcome alone, and the summary comes with the next
message."""

import uuid
from datetime import date, timedelta

from sqlalchemy import select, update

from ava.content.tables import users
from whatsapp.setup_lines import ID
from whatsapp.sign_up_lines import ID as SIGN_UP_ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import before_the_username_question
from ..support.whatsapp_talk import Talk, talk


async def _joined_the_day_before(databases: Databases, chat: Talk, lid: str) -> uuid.UUID:
    await chat.say(lid, "halo")
    await chat.say(lid, "setuju")
    user_id = uuid.UUID(chat.newcomers.told[-1])
    a_day_earlier = users.c.created_at - timedelta(days=1)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(created_at=a_day_earlier)
        )
    return user_id


async def _summary_sent_for(databases: Databases, user_id: uuid.UUID) -> date | None:
    query = select(users.c.summary_sent_for).where(users.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return await connection.scalar(query)


async def test_the_last_setup_answer_gets_the_welcome_without_a_summary(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined_the_day_before(databases, chat, lid)
        asked_currency = await chat.say(lid, "2")  # Bahasa Indonesia
        asked_zone = await chat.say(lid, "1")  # Rupiah
        closing = await chat.say(lid, "1")  # WIB
    assert len(asked_currency) == len(asked_zone) == 1  # each question alone
    done = ID.done.format(language="Bahasa Indonesia", currency="Rupiah (Rp)", zone="WIB")
    welcome = SIGN_UP_ID.welcome.format(edit="ubah", help="bantuan")
    assert before_the_username_question(closing, "id") == [f"{done}\n\n{welcome}"]
    assert await _summary_sent_for(databases, user_id) is None


async def test_the_summary_held_back_in_the_setup_comes_with_the_next_message(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined_the_day_before(databases, chat, lid)
        await chat.say(lid, "nanti")  # the setup ends, its defaults kept
        after = await chat.say(lid, "bantuan")
    assert len(after) == 2  # the summary above the help
    assert await _summary_sent_for(databases, user_id) is not None
