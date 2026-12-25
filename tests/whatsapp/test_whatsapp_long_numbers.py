"""A number too long for Python's int() (past 4,300 digits) where Yosan reads a choice: the
category after "3", an amount's numbered readings and a setup answer (bug hunt 112). Each
is answered, never with a 500 that WAHA would send again. Past the setup, such a message is
also past Ava's 4,096 characters, so it's told it is too long before a choice is read (bug
hunt 113); the setup reads its answers first, so there the digit bound is what holds."""

from typing import Final

from ava.request.request_fields import MAX_MESSAGE_CHARS
from bot.report_lines import report_lines_in
from whatsapp.lines import ID
from whatsapp.setup_lines import ID as SETUP_ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

# Past int()'s 4,300-digit limit, and still far under the webhook's 256 KB body cap.
LONG_NUMBER: Final = "9" * 4400


async def test_three_and_a_number_too_long_for_int_is_told_it_is_too_long(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        [heard] = await chat.say(lid, f"3 {LONG_NUMBER}")
    assert heard == report_lines_in("id").too_long.format(limit=MAX_MESSAGE_CHARS)


async def test_a_number_too_long_for_int_while_choosing_an_amount_is_read_as_an_entry(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 25")  # Rp25 or Rp25.000: the numbered choice
        heard = await chat.say(lid, LONG_NUMBER)
    assert not any(ID.pick_amount in text for text in heard)  # not asked to pick again


async def test_a_number_too_long_for_int_during_the_setup_is_read_as_an_entry(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
        heard = await chat.say(lid, LONG_NUMBER)
        after = await chat.say(lid, "2")
    assert not any(SETUP_ID.not_an_answer in text for text in heard)
    assert not any(text.startswith(SETUP_ID.currency_question) for text in after)  # closed
