"""Connecting a chat from WhatsApp's side (D71, W3): "HUBUNGKAN <code>", the masked account,
"ya", and the limits on chats no account has connected."""

import pytest
from sqlalchemy import func, select

from ava.content.tables import entry_drafts
from bot import replies
from whatsapp.limits import REPLIES_PER_MINUTE
from whatsapp.lines import EN, ID, JA
from whatsapp.newcomer_lines import ID as NEWCOMER_ID
from whatsapp.sign_up_lines import ID as SIGN_UP_ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import (
    add_email,
    connect_directly,
    connected_person,
    ready_person,
    whatsapp_id_of,
)
from ..support.whatsapp_talk import is_agreement, talk

STRANGER_REPLIES = 3  # the bot's newcomer limit: 3 replies per 10 minutes


async def test_a_code_then_ya_connects_the_chat_after_showing_the_masked_account(
    databases: Databases,
) -> None:
    user_id, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        code = await chat.new_code(user_id)
        [question] = await chat.say(lid, f"HUBUNGKAN {code}")
        assert await whatsapp_id_of(databases.app, user_id) is None
        [connected] = await chat.say(lid, "ya")
    assert "@r***a" in question
    assert connected == ID.connected
    assert await whatsapp_id_of(databases.app, user_id) == lid


async def test_an_account_without_a_telegram_username_is_asked_about_by_its_email(
    databases: Databases,
) -> None:
    user_id = await ready_person(databases.app, telegram_user_id=None, username=None)
    await add_email(databases.app, user_id, "rina.putri@gmail.com")
    async with talk(databases.app) as chat:
        [question] = await chat.say(new_lid(), f"HUBUNGKAN {await chat.new_code(user_id)}")
    assert "r***@gmail.com" in question
    assert "Rina" not in question


async def test_a_telegram_username_is_still_shown_before_an_email(databases: Databases) -> None:
    user_id = await ready_person(databases.app)
    await add_email(databases.app, user_id, "rina.putri@gmail.com")
    async with talk(databases.app) as chat:
        [question] = await chat.say(new_lid(), f"HUBUNGKAN {await chat.new_code(user_id)}")
    assert "@r***a" in question


async def test_the_question_is_asked_in_the_language_the_connect_word_was_typed_in(
    databases: Databases,
) -> None:
    user_id = await ready_person(databases.app, language="en")
    async with talk(databases.app) as chat:
        [question] = await chat.say(new_lid(), f"connect {await chat.new_code(user_id)}")
    assert question.startswith(EN.connect_ask.split("{")[0])


@pytest.mark.usefixtures("japanese_on")
async def test_connected_is_said_in_the_accounts_own_language(databases: Databases) -> None:
    user_id, lid = await ready_person(databases.app, language="ja"), new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        [connected] = await chat.say(lid, "ya")
    assert connected == JA.connected


async def test_a_message_between_the_code_and_ya_leaves_the_chat_unconnected(
    databases: Databases,
) -> None:
    user_id, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        await chat.say(lid, "kopi 35rb")
        assert await whatsapp_id_of(databases.app, user_id) is None
        await chat.say(lid, "ya")  # Ava still holds the claim, so this ya confirms it
    assert await whatsapp_id_of(databases.app, user_id) == lid


async def test_a_wrong_code_says_so_and_connects_nothing(databases: Databases) -> None:
    user_id, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        [reply] = await chat.say(lid, "HUBUNGKAN 000000")
        await chat.say(lid, "ya")
    assert reply == ID.connect_unknown
    assert await whatsapp_id_of(databases.app, user_id) is None


@pytest.mark.parametrize("code", ["12345", "1234567", "1"])
async def test_a_connected_persons_code_of_the_wrong_length_is_told_its_length_not_drafted(
    databases: Databases, code: str
) -> None:
    """Bug 132: one digit short, "HUBUNGKAN 12345" became a draft for Rp12.345."""
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, f"HUBUNGKAN {code}")
    assert heard == [ID.connect_code_digits]
    async with databases.owner.connect() as connection:
        assert await connection.scalar(select(func.count()).select_from(entry_drafts)) == 0


async def test_codes_of_the_wrong_length_count_toward_the_wrong_code_limit(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        short = [await chat.say(lid, "HUBUNGKAN 12345") for _ in range(5)]
        sixth = await chat.say(lid, "HUBUNGKAN 12345")
    assert short == [[ID.connect_code_digits]] * 5
    assert sixth == [ID.too_many_codes]


async def test_after_five_wrong_codes_a_chat_hears_too_many_once_then_nothing(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        wrong = [await chat.say(lid, "HUBUNGKAN 000000") for _ in range(5)]
        sixth = await chat.say(lid, "HUBUNGKAN 000000")
        seventh = await chat.say(lid, "HUBUNGKAN 000000")
    assert wrong == [[ID.connect_unknown]] * 5
    assert (sixth, seventh) == ([ID.too_many_codes], [])


async def test_a_right_code_is_refused_once_the_chat_has_spent_its_tries(
    databases: Databases,
) -> None:
    user_id, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        for _ in range(5):
            await chat.say(lid, "HUBUNGKAN 000000")
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        await chat.say(lid, "ya")
    assert await whatsapp_id_of(databases.app, user_id) is None


async def test_a_chat_connected_to_one_account_cannot_be_claimed_by_another(
    databases: Databases,
) -> None:
    first, lid = await ready_person(databases.app), new_lid()
    second = await ready_person(databases.app, telegram_user_id=5151, username="budi")
    await connect_directly(databases.app, first, lid)
    async with talk(databases.app) as chat:
        [reply] = await chat.say(lid, f"HUBUNGKAN {await chat.new_code(second)}")
    assert reply == ID.connect_taken
    assert await whatsapp_id_of(databases.app, second) is None


async def test_an_unconnected_chat_hears_the_agreement_then_two_reminders_then_nothing(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        heard = [await chat.say(lid, "halo") for _ in range(STRANGER_REPLIES + 1)]
    reminder = NEWCOMER_ID.reminder.format(agree="setuju", connect="HUBUNGKAN")
    assert is_agreement(heard[0])
    assert heard[1:STRANGER_REPLIES] == [[reminder]] * (STRANGER_REPLIES - 1)
    assert heard[STRANGER_REPLIES] == []


async def test_wrong_codes_share_the_strangers_half_of_the_replies(databases: Databases) -> None:
    """Strangers' replies, wrong codes included, take at most half of WhatsApp's pace, so a
    crowd of numbers sending made-up codes can't crowd out connected people."""
    async with talk(databases.app) as chat:
        for _ in range(REPLIES_PER_MINUTE // 2):
            assert is_agreement(await chat.say(new_lid(), "halo"))
        heard = await chat.say(new_lid(), "HUBUNGKAN 000000")
    assert heard == []


async def test_an_unconnected_chat_is_told_in_the_language_of_a_word_it_typed(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        assert is_agreement(await chat.say(new_lid(), "help"), "en")


async def test_the_reply_goes_back_to_the_chat_that_wrote(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
    assert chat.waha.sent_to == [lid]


async def test_a_draft_written_after_the_connect_question_is_saved_by_ya(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        await chat.say(lid, "kopi 35rb")
        [saved] = await chat.say(lid, "ya")
    assert replies.LINES["id"].saved_heading in saved


async def test_the_connect_question_carries_whatsapps_clauses(databases: Databases) -> None:
    """ "ya" accepts WhatsApp's clauses too, so the question shows them (D90)."""
    user_id, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        [question] = await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
    assert SIGN_UP_ID.whatsapp_terms in question
    assert question.startswith(ID.connect_ask.split("{")[0])
