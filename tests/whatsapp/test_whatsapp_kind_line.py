"""The kind line in WhatsApp (D156): its plain numbered lines as Ava wrote them, never boxed,
with no rating line under it and no 👍 that rates it; an entry in the same message is offered
as ever, with the line after it. Every message is made up."""

from ava.ask.kind_line import kind_text
from bot.lines_id import ID as BOT_ID

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk
from .test_whatsapp_ratings import CountedModel


async def test_the_kind_line_is_sent_as_plain_lines_with_no_rating_line(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    counted = CountedModel()
    async with talk(databases.app, counted.model()) as chat:
        answered = await chat.say(lid, "pinjol nagih terus aku pengen mati")
        thumb = await chat.say(lid, "👍")

    assert answered[-1] == kind_text("about_debt", "id")
    assert BOT_ID.answer_rated not in thumb  # nothing was kept for a thumb to rate
    assert counted.calls == 0


async def test_an_entry_beside_a_wish_to_die_is_offered_with_the_kind_line_after_it(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        answered = await chat.say(lid, "pengen mati aja, makan 20rb")

    assert "20" in answered[-2]  # the entry's draft, offered as ever
    assert answered[-1] == kind_text("plain", "id")
