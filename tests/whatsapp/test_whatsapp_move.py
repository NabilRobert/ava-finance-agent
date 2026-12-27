"""A new WhatsApp takes over an account with no Telegram only once the WhatsApp connected
now sends the same code (bug 138): a web session alone, perhaps someone else's, never moves
the account away from the owner's chat, however it tries."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from ava.content.tables import pending_deletions, users
from ava.content.whatsapp_tables import whatsapp_connect_codes
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from whatsapp.lines import LINES

from ..conftest import Databases
from ..support.ava_client import OPERATOR_CONTACT, headers
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import add_email, connected_person, set_status, whatsapp_id_of
from ..support.whatsapp_talk import Talk, talk

ID = LINES["id"]
HELD = ID.move_held.format(connect="HUBUNGKAN", contact=f" ({OPERATOR_CONTACT})")
SIGNED_IN = ID.new_sign_in.format(time="26/12 14:02", not_me="bukan saya")


async def _claim(chat: Talk, lid: str, code: str) -> list[str]:
    await chat.say(lid, f"HUBUNGKAN {code}")
    return await chat.say(lid, "ya")


async def _sessions_ended(databases: Databases, user_id: uuid.UUID) -> bool:
    query = select(users.c.sessions_valid_after).where(users.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return await connection.scalar(query) is not None


async def test_a_new_number_alone_only_holds_the_move(databases: Databases) -> None:
    user_id, old = await connected_person(databases.app, telegram_user_id=None)
    new = new_lid()
    async with talk(databases.app) as chat:
        held = await _claim(chat, new, await chat.new_code(user_id))
        again = await chat.say(new, "ya")
        from_the_old = await chat.say(old, "kopi 35rb")
    assert held == [HELD]
    assert again == [HELD]  # its "ya" never finishes it
    assert "Rp35.000" in from_the_old[-1]
    assert await whatsapp_id_of(databases.app, user_id) == old


async def test_the_owner_still_hears_of_a_sign_in_and_can_say_bukan_saya(
    databases: Databases,
) -> None:
    """Someone signed in on the web asks to move the WhatsApp number to another phone. The
    new phone never hears of the sign-in, the old number does, and "bukan saya" there ends
    every web session."""
    user_id, old = await connected_person(databases.app, telegram_user_id=None)
    async with databases.owner.begin() as connection:
        signed_in_at = datetime(2026, 12, 26, 7, 2, tzinfo=UTC)
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(signin_notice_due_at=signed_in_at, time_zone="Asia/Jakarta")
        )
    stranger = new_lid()
    async with talk(databases.app) as chat:
        await _claim(chat, stranger, await chat.new_code(user_id))
        to_the_stranger = await chat.say(stranger, "halo")
        to_the_owner = await chat.say(old, "bantuan")
        await chat.say(old, "bukan saya")
    assert SIGNED_IN not in to_the_stranger
    assert SIGNED_IN in to_the_owner
    assert await _sessions_ended(databases, user_id)


async def test_the_old_number_sending_the_same_code_finishes_the_move(
    databases: Databases,
) -> None:
    user_id, old = await connected_person(databases.app, telegram_user_id=None)
    new = new_lid()
    async with talk(databases.app) as chat:
        code = await chat.new_code(user_id)
        await _claim(chat, new, code)
        moved = await chat.say(old, f"HUBUNGKAN {code}")
        from_the_new = await chat.say(new, "kopi 35rb")
    assert moved == [ID.moved]
    assert "Rp35.000" in from_the_new[-1]
    assert await whatsapp_id_of(databases.app, user_id) == new


async def test_an_email_added_first_changes_nothing(databases: Databases) -> None:
    """An intruder signed in on the web can add an email before trying."""
    user_id, old = await connected_person(databases.app, telegram_user_id=None)
    await add_email(databases.app, user_id, "intruder@example.com")
    async with talk(databases.app) as chat:
        held = await _claim(chat, new_lid(), await chat.new_code(user_id))
    assert held == [HELD]
    assert await whatsapp_id_of(databases.app, user_id) == old


async def test_with_telegram_a_new_number_connects_at_its_ya(databases: Databases) -> None:
    user_id, _ = await connected_person(databases.app, telegram_user_id=4343)
    new = new_lid()
    async with talk(databases.app) as chat:
        connected = await _claim(chat, new, await chat.new_code(user_id))
    assert connected == [ID.connected]
    assert await whatsapp_id_of(databases.app, user_id) == new


async def test_disconnecting_on_the_web_then_connecting_is_refused(databases: Databases) -> None:
    user_id, old = await connected_person(databases.app, telegram_user_id=None)
    await add_email(databases.app, user_id, "rina@example.com")
    async with talk(databases.app) as chat:
        refused = await chat.ava.delete(f"/v1/people/{user_id}/whatsapp", headers=headers())
        state = (await chat.ava.get(f"/v1/people/{user_id}/whatsapp", headers=headers())).json()
    assert refused.status_code == 409
    assert state["is_only_chat"] and not state["is_only_way_in"]
    assert await whatsapp_id_of(databases.app, user_id) == old


async def test_two_new_numbers_move_only_with_the_code_the_old_one_sends(
    databases: Databases,
) -> None:
    user_id, old = await connected_person(databases.app, telegram_user_id=None)
    first, second = new_lid(), new_lid()
    async with talk(databases.app) as chat:
        first_code = await chat.new_code(user_id)
        await _claim(chat, first, first_code)
        second_tries_it = await chat.say(second, f"HUBUNGKAN {first_code}")
        second_code = await chat.new_code(user_id)  # drops the first's waiting move
        await _claim(chat, second, second_code)
        stale = await chat.say(old, f"HUBUNGKAN {first_code}")
        assert await whatsapp_id_of(databases.app, user_id) == old
        await chat.say(old, f"HUBUNGKAN {second_code}")
    assert second_tries_it == [ID.connect_unknown]  # the first holds it
    assert stale == [ID.connect_unknown]
    assert await whatsapp_id_of(databases.app, user_id) == second


async def test_a_used_or_expired_code_moves_nothing(databases: Databases) -> None:
    user_id, old = await connected_person(databases.app, telegram_user_id=None)
    new, later = new_lid(), new_lid()
    async with talk(databases.app) as chat:
        code = await chat.new_code(user_id)
        await _claim(chat, new, code)
        await chat.say(old, f"HUBUNGKAN {code}")
        reused = await chat.say(later, f"HUBUNGKAN {code}")  # the move's code, again
        expiring = await chat.new_code(user_id)
        await _claim(chat, later, expiring)
        async with databases.owner.begin() as connection:
            run_out = datetime.now(UTC) - timedelta(seconds=1)
            await connection.execute(update(whatsapp_connect_codes).values(expires_at=run_out))
        too_late = await chat.say(new, f"HUBUNGKAN {expiring}")
    assert reused == [ID.connect_unknown]
    assert too_late == [ID.connect_unknown]
    assert await whatsapp_id_of(databases.app, user_id) == new


async def test_a_blocked_account_never_moves(databases: Databases) -> None:
    user_id, old = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        code = await chat.new_code(user_id)
        await _claim(chat, new_lid(), code)
        await set_status(databases.app, user_id, ApprovalStatus.DECLINED)  # what Block sets (D91)
        await chat.say(old, f"HUBUNGKAN {code}")
    assert await whatsapp_id_of(databases.app, user_id) == old


async def test_an_account_being_deleted_never_moves(databases: Databases) -> None:
    user_id, old = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        code = await chat.new_code(user_id)
        await _claim(chat, new_lid(), code)
        now = datetime.now(UTC)
        async with databases.owner.begin() as connection:
            await connection.execute(
                pending_deletions.insert().values(
                    owner_kind=OwnerKind.USER,
                    owner_id=user_id,
                    requested_at=now,
                    delete_after=now + timedelta(days=3),
                )
            )
        await chat.say(old, f"HUBUNGKAN {code}")
    assert await whatsapp_id_of(databases.app, user_id) == old


async def test_a_restart_between_the_two_steps_keeps_the_move_waiting(
    databases: Databases,
) -> None:
    user_id, old = await connected_person(databases.app, telegram_user_id=None)
    new = new_lid()
    async with talk(databases.app) as chat:
        code = await chat.new_code(user_id)
        await _claim(chat, new, code)
    async with talk(databases.app) as restarted:
        still_held = await restarted.say(new, "ya")
        state = await restarted.ava.get(f"/v1/people/{user_id}/whatsapp", headers=headers())
        moved = await restarted.say(old, f"HUBUNGKAN {code}")
    assert still_held == [HELD]
    assert state.json()["is_move_waiting"]
    assert moved == [ID.moved]
    assert await whatsapp_id_of(databases.app, user_id) == new


async def test_a_new_code_drops_the_waiting_move(databases: Databases) -> None:
    user_id, old = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await _claim(chat, new_lid(), await chat.new_code(user_id))
        fresh = await chat.new_code(user_id)
        asked = await chat.say(old, f"HUBUNGKAN {fresh}")
        state = await chat.ava.get(f"/v1/people/{user_id}/whatsapp", headers=headers())
    assert asked != [ID.moved]  # asked to connect itself again, as ever
    assert not state.json()["is_move_waiting"]
    assert await whatsapp_id_of(databases.app, user_id) == old
