"""A number too long for Python's int() (past 4,300 digits) where Yosan reads a choice: the
setup's answers and a category after "3" (bug hunt 112), read without a crash that would
answer WAHA with a 500 and get the message sent again.

The setup reads its answers before the length check, so a whole message reaches it. After
the setup, a message past Ava's 4,096 characters is told it is too long first (bug hunt
113), so the edit reader is tested directly, where the digit bound is what holds (bug hunt
115). An amount's pick reads only read_choice_number, tested on its own.
"""

from typing import Final

from ava.parsing.amount import Currency
from whatsapp.edit_reading import read_edit
from whatsapp.setup_lines import ID as SETUP_ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_talk import talk

# Past int()'s 4,300-digit limit, and still far under the webhook's 256 KB body cap.
LONG_NUMBER: Final = "9" * 4400
CATEGORIES: Final = ("Makanan", "Transportasi", "Belanja")


def test_three_and_a_number_too_long_for_int_is_off_the_list() -> None:
    assert read_edit(f"3 {LONG_NUMBER}", Currency.IDR, CATEGORIES) == "off_list"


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
