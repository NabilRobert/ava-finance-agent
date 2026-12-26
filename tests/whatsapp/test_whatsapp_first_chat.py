"""WhatsApp as a web sign-up's first chat (D87), behind WEB_SIGNUP_ON (D94): with the switch
on, a waiting web sign-up connects WhatsApp and is let in; with it off, none of it is
reachable."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_connect_codes
from ava.deletion.retention import purge_expired
from ava.metadata.vocabulary import ApprovalStatus
from ava.whatsapp.confirm import confirm_connect
from ava.whatsapp.connect import WhatsAppChat, claim_connect_code, create_connect_code
from ava.whatsapp.notices import is_whatsapp_only
from whatsapp.help_lines import ID as HELP_ID
from whatsapp.lines import ID

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.whatsapp_fixtures import WEB_URL, new_lid
from ..support.whatsapp_people import add_email, ready_person, set_status
from ..support.whatsapp_talk import talk

EMAIL = "rina.web@example.com"
SHOWN_EMAIL = "r***@example.com"  # as "Connect Telegram" shows it
AFTER_THE_CLEAN_UP = timedelta(days=30)  # well past the 7 days an unconnected sign-up has


# Any 32 bytes: these tests make and claim codes themselves, past the API.
MASTER_KEY = b"w" * 32


async def _waiting_web_sign_up(databases: Databases) -> uuid.UUID:
    """An email sign-up that accepted the agreement and waits, pending, for a chat (D78)."""
    user_id = await ready_person(databases.app, telegram_user_id=None, username=None)
    await add_email(databases.app, user_id, EMAIL)
    await set_status(databases.app, user_id, ApprovalStatus.PENDING)
    return user_id


async def _status(databases: Databases, user_id: uuid.UUID) -> str | None:
    """The account's approval status; None once the account is deleted."""
    async with databases.app.connect() as connection:
        return await connection.scalar(
            select(users.c.approval_status).where(users.c.user_id == user_id)
        )


async def _expire_codes(databases: Databases) -> None:
    """Every connect code runs out, as five minutes passing would do."""
    async with databases.app.begin() as connection:
        await connection.execute(
            update(whatsapp_connect_codes).values(
                expires_at=datetime.now(UTC) - timedelta(seconds=1)
            )
        )


async def test_a_web_sign_up_connects_whatsapp_and_is_let_in(databases: Databases) -> None:
    user_id, lid = await _waiting_web_sign_up(databases), new_lid()
    async with talk(databases.app, is_web_signup_on=True) as chat:
        code = await chat.new_code(user_id)
        question = await chat.say(lid, f"HUBUNGKAN {code}")
        answer = await chat.say(lid, "ya")
    assert SHOWN_EMAIL in question[0]  # the email, masked: never the phone
    assert answer == [ID.connected]
    assert await _status(databases, user_id) == ApprovalStatus.APPROVED
    assert chat.newcomers.told == [str(user_id)]
    assert chat.newcomers.joined_by == ["web_sign_up"]


async def test_after_whatsapp_first_the_clean_up_keeps_them_and_notices_come_by_reply(
    databases: Databases,
) -> None:
    """WhatsApp-only, so the admin's fixes and password notices wait for their next reply
    (D89), and the 7-day clean-up of unconnected sign-ups never touches them."""
    user_id, lid = await _waiting_web_sign_up(databases), new_lid()
    async with talk(databases.app, is_web_signup_on=True) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        await chat.say(lid, "ya")
    await purge_expired(databases.owner, datetime.now(UTC) + AFTER_THE_CLEAN_UP)
    assert await _status(databases, user_id) == ApprovalStatus.APPROVED
    async with databases.app.connect() as connection:
        assert await is_whatsapp_only(connection, user_id)


async def test_an_approved_person_connecting_is_no_newcomer(databases: Databases) -> None:
    user_id, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app, is_web_signup_on=True) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        await chat.say(lid, "ya")
    assert chat.newcomers.told == []


async def test_with_the_switch_off_a_web_sign_up_gets_no_code(databases: Databases) -> None:
    user_id = await _waiting_web_sign_up(databases)
    async with talk(databases.app) as chat:
        response = await chat.ava.post(f"/v1/people/{user_id}/whatsapp/codes", headers=headers())
    assert response.json()["status"] == "refused"
    assert await _status(databases, user_id) == ApprovalStatus.PENDING


async def test_with_the_switch_off_a_ya_never_lets_a_web_sign_up_in(
    databases: Databases,
) -> None:
    """A code made while the switch was on, answered after it was turned off."""
    user_id, chat = await _waiting_web_sign_up(databases), WhatsAppChat(new_lid(), None)
    now = datetime.now(UTC)
    async with databases.app.begin() as connection:
        code = await create_connect_code(connection, MASTER_KEY, user_id, now)
        await claim_connect_code(connection, MASTER_KEY, code.code, chat, now)
        connected = await confirm_connect(connection, chat, now, is_web_signup_on=False)
    assert connected is None
    assert await _status(databases, user_id) == ApprovalStatus.PENDING


async def test_a_sign_up_that_has_not_accepted_the_agreement_gets_no_code(
    databases: Databases,
) -> None:
    user_id = await ready_person(databases.app, telegram_user_id=None, has_accepted=False)
    await add_email(databases.app, user_id, EMAIL)
    await set_status(databases.app, user_id, ApprovalStatus.PENDING)
    async with talk(databases.app, is_web_signup_on=True) as chat:
        response = await chat.ava.post(f"/v1/people/{user_id}/whatsapp/codes", headers=headers())
    assert response.json()["status"] == "refused"


async def test_a_blocked_account_gets_no_code_with_the_switch_on(databases: Databases) -> None:
    user_id = await _waiting_web_sign_up(databases)
    await set_status(databases.app, user_id, ApprovalStatus.DECLINED)
    async with talk(databases.app, is_web_signup_on=True) as chat:
        response = await chat.ava.post(f"/v1/people/{user_id}/whatsapp/codes", headers=headers())
    assert response.json()["status"] == "refused"


async def test_web_points_a_whatsapp_first_person_to_email_sign_in(databases: Databases) -> None:
    """They signed up on the web by email: "web" isn't "the web needs Telegram" for them."""
    user_id, lid = await _waiting_web_sign_up(databases), new_lid()
    async with talk(databases.app, is_web_signup_on=True) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        await chat.say(lid, "ya")
        await chat.say(lid, "halo")  # yesterday's summary comes first
        web = await chat.say(lid, "web")
        helped = await chat.say(lid, "bantuan")
    assert web == [ID.web_by_email.format(url=WEB_URL)]
    assert f"• *web* · */web*: {HELP_ID.web_by_email}" in helped[0]
    assert HELP_ID.web_needs_telegram not in helped[0]


async def test_with_the_switch_on_a_wrong_code_points_to_the_connect_page(
    databases: Databases,
) -> None:
    """A web sign-up whose code ran out isn't left to sign up again in the chat (D87)."""
    async with talk(databases.app, is_web_signup_on=True) as chat:
        answer = await chat.say(new_lid(), "HUBUNGKAN 000000")
    assert answer == [f"{ID.connect_unknown}\n\n{ID.connect_unknown_web_sign_up}"]


async def test_with_the_switch_off_a_wrong_code_says_only_that(databases: Databases) -> None:
    """No web sign-up to point to while the switch is off."""
    async with talk(databases.app) as chat:
        answer = await chat.say(new_lid(), "HUBUNGKAN 000000")
    assert answer == [ID.connect_unknown]


async def test_with_the_switch_on_ya_to_an_expired_code_points_to_the_connect_page(
    databases: Databases,
) -> None:
    user_id, lid = await _waiting_web_sign_up(databases), new_lid()
    async with talk(databases.app, is_web_signup_on=True) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        await _expire_codes(databases)
        answer = await chat.say(lid, "ya")
    assert answer == [f"{ID.connect_unknown}\n\n{ID.connect_unknown_web_sign_up}"]
    assert await _status(databases, user_id) == ApprovalStatus.PENDING
