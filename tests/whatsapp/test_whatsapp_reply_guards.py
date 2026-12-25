"""Replies that would spend WhatsApp's pace or fall silent (bug hunt 113).

Someone who owes a newer agreement hears it at most as often as a stranger hears the guide,
as on Telegram (bot/people.py), while their "setuju" is still answered. A message longer
than Ava takes is told it's too long, instead of getting Ava's 422 and silence.
"""

from ava.agreement import CURRENT_VERSION
from ava.request.request_fields import MAX_MESSAGE_CHARS, MAX_QUESTION_CHARS
from bot.newcomer_limit import PER_PERSON
from bot.report_lines import report_lines_in
from whatsapp.sign_up_lines import ID as SIGN_UP_ID

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

MESSAGES = PER_PERSON.amount + 3  # past the newcomer limit's replies for one chat
TOO_LONG = report_lines_in("id").too_long.format(limit=MAX_MESSAGE_CHARS)
TOO_LONG_A_QUESTION = report_lines_in("id").too_long.format(limit=MAX_QUESTION_CHARS)
QUESTION_WORDS = "kenapa pengeluaranku naik terus "  # no amount: read as a question
ENTRY = "kopi 35rb "


def _entry_of_length(length: int) -> str:
    return ENTRY + "a" * (length - len(ENTRY))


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


async def test_a_message_past_avas_limit_is_told_it_is_too_long(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await chat.say(lid, "bantuan")  # takes yesterday's summary out of the way
        heard = await chat.say(lid, _entry_of_length(MAX_MESSAGE_CHARS + 1))
    assert heard == [TOO_LONG]


async def test_a_message_of_exactly_avas_limit_is_read_as_usual(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await chat.say(lid, "bantuan")
        heard = await chat.say(lid, _entry_of_length(MAX_MESSAGE_CHARS))
    assert len(heard) == 1
    assert heard != [TOO_LONG]


async def test_a_too_long_message_while_a_draft_is_edited_is_told_it_is_too_long(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await chat.say(lid, "bantuan")
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        heard = await chat.say(lid, _entry_of_length(MAX_MESSAGE_CHARS + 1))
    assert heard == [TOO_LONG]


def _question_of_length(length: int) -> str:
    return (QUESTION_WORDS * (length // len(QUESTION_WORDS) + 1))[:length]


async def test_a_question_past_asks_limit_is_told_it_is_too_long(databases: Databases) -> None:
    """Under a message's limit but past a question's: Ava's Ask would refuse it (bug hunt 115)."""
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await chat.say(lid, "bantuan")
        heard = await chat.say(lid, _question_of_length(MAX_QUESTION_CHARS + 1))
    assert heard == [TOO_LONG_A_QUESTION]


async def test_a_question_of_exactly_asks_limit_is_answered(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await chat.say(lid, "bantuan")
        heard = await chat.say(lid, _question_of_length(MAX_QUESTION_CHARS))
    assert len(heard) == 1
    assert heard != [TOO_LONG_A_QUESTION]
