"""A test user on WhatsApp (D160) never pays, so no price or length is offered to them."""

import pytest
from sqlalchemy import update

from ava.content.tables import users
from bot.plan_answers import nothing_to_pay

from ..conftest import Databases
from ..support.plan_chats import PayingPerson
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk


@pytest.mark.parametrize("text", ["perpanjang", "perpanjang 3 bulan", "cara bayar paket"])
async def test_renewing_or_paying_says_there_is_nothing_to_pay(
    databases: Databases, text: str
) -> None:
    user_id, lid = await connected_person(databases.app)
    await PayingPerson(databases, user_id).can_sign_up()
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(is_test_user=True)
        )
    async with talk(databases.app, is_paying=True) as chat:
        said = await chat.say(lid, text)
    assert nothing_to_pay("id") in said
    assert "Rp" not in "\n".join(said)
