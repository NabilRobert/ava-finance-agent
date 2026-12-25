"""Replies that would spend WhatsApp's pace or fall silent (bug hunt 113).

Someone who owes a newer agreement hears it at most as often as a stranger hears the guide,
as on Telegram (bot/people.py), while their "setuju" is still answered.
"""

from ava.agreement import CURRENT_VERSION
from bot.newcomer_limit import PER_PERSON
from whatsapp.sign_up_lines import ID as SIGN_UP_ID

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

MESSAGES = PER_PERSON.amount + 3  # past the newcomer limit's replies for one chat


async def test_someone_owing_a_newer_agreement_hears_it_at_most_the_newcomer_limit(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None, has_accepted=False)
    async with talk(databases.app) as chat:
        heard = [await chat.say(lid, f"halo {number}") for number in range(MESSAGES)]
    answered = [texts for texts in heard if texts]
    assert len(answered) == PER_PERSON.amount
    assert heard[-1] == []


async def test_setuju_past_the_limit_still_accepts_the_newer_agreement(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None, has_accepted=False)
    async with talk(databases.app) as chat:
        for number in range(MESSAGES):
            await chat.say(lid, f"halo {number}")
        accepted = await chat.say(lid, "setuju")
    assert accepted == [SIGN_UP_ID.accepted.format(version=CURRENT_VERSION)]
