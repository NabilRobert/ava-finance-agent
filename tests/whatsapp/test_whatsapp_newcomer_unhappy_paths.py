"""The newcomer guide's unhappy paths: odd input, the wrong order, a restart, a stranger
who keeps typing, a deleted blocked chat (D91), and someone already in, who never gets the
newcomer guide. Giving up and coming back later is in test_whatsapp_newcomer_guide.py."""

import base64
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ava.agreement import CURRENT_VERSION
from ava.deletion.blocked_list import blocked_list_key
from ava.deletion.owners import DeletionLists, purge_due_deletions
from ava.entries.file_store import FileStore
from ava.people.approvals import block_person
from bot.agreement import RENEWED
from whatsapp.limits import REPLIES_PER_MINUTE
from whatsapp.lines import ID as OWN_ID
from whatsapp.newcomer_lines import ID as NEWCOMER_ID
from whatsapp.sign_up_lines import ID as SIGN_UP_ID

from ..conftest import Databases
from ..support.ava_client import MASTER_KEY
from ..support.whatsapp_fixtures import new_lid, photo_event, text_event
from ..support.whatsapp_people import connect_directly, ready_person
from ..support.whatsapp_talk import Talk, is_agreement, talk

STRANGER_REPLIES = 3  # the bot's newcomer limit: 3 replies per 10 minutes
ALL_STRANGERS = REPLIES_PER_MINUTE // 2  # strangers together get half of WhatsApp's pace
AFTER_THE_BLOCK = timedelta(days=8)  # Block deletes a week later (D91)


async def test_a_voice_note_from_a_stranger_gets_nothing_and_uses_no_share(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        voice_note = await chat.send(photo_event(lid, mimetype="audio/ogg; codecs=opus"))
        heard = [await chat.say(lid, "halo") for _ in range(STRANGER_REPLIES)]
    assert voice_note == []
    assert all(each != [] for each in heard)  # all three of the share still there


async def test_an_empty_message_from_a_stranger_gets_the_guide_without_not_saved(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        heard = await chat.send(text_event(new_lid(), "   "))
    assert is_agreement(heard)
    assert NEWCOMER_ID.not_saved not in heard[0]


async def test_ya_before_anything_was_shown_gets_the_guide_and_opens_nothing(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        heard = await chat.say(new_lid(), "ya")
    assert is_agreement(heard)
    assert chat.newcomers.told == []


async def test_batal_before_anything_was_shown_gets_the_guide(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        heard = await chat.say(new_lid(), "batal")
    assert is_agreement(heard)


async def test_a_wrong_code_first_is_answered_as_a_code_then_the_guide_follows(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        code = await chat.say(lid, "HUBUNGKAN 000000")
        heard = await chat.say(lid, "halo")
    assert code == [OWN_ID.connect_unknown]
    assert is_agreement(heard)  # the whole guide: the code reply showed no summary


async def test_after_a_restart_a_strangers_message_gets_the_whole_guide_again(
    databases: Databases,
) -> None:
    """The service forgot it showed the guide, so no reminder points to a summary that
    "setuju" could no longer accept."""
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
    async with talk(databases.app) as restarted:
        heard = await restarted.say(lid, "kopi 35rb")
    assert is_agreement(heard)
    assert NEWCOMER_ID.not_saved in heard[0]


async def test_a_stranger_who_keeps_typing_hears_three_replies_then_nothing(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        heard = [await chat.say(lid, "kopi 35rb") for _ in range(STRANGER_REPLIES + 2)]
    assert is_agreement(heard[0])
    assert [len(each) for each in heard] == [1, 1, 1, 0, 0]


async def test_a_stranger_past_the_cap_can_still_accept_with_setuju(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        for _ in range(STRANGER_REPLIES + 2):
            await chat.say(lid, "kopi 35rb")
        accepted = await chat.say(lid, "setuju")
    assert accepted != []
    assert len(chat.newcomers.told) == 1


async def _blocked_and_purged(chat: Talk, databases: Databases, tmp_path: Path, lid: str) -> None:
    """Signed up in the chat, blocked by the admin, deleted by the purge (D91)."""
    chat.waha.pair(lid, "628123450001")
    await chat.say(lid, "halo")
    await chat.say(lid, "setuju")
    async with databases.app.begin() as connection:
        await block_person(connection, uuid.UUID(chat.newcomers.told[0]), datetime.now(UTC))
    later = datetime.now(UTC) + AFTER_THE_BLOCK
    key = blocked_list_key(base64.b64decode(MASTER_KEY))
    await purge_due_deletions(databases.owner, later, FileStore(tmp_path), lists=DeletionLists(key))


async def test_a_deleted_blocked_chats_expense_hears_nothing_and_uses_no_share(
    databases: Databases, tmp_path: Path
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _blocked_and_purged(chat, databases, tmp_path, lid)  # its "halo" took one place
        blocked = [await chat.say(lid, "kopi 35rb") for _ in range(ALL_STRANGERS)]
        stranger = await chat.say(new_lid(), "halo")
    assert blocked == [[]] * ALL_STRANGERS
    assert is_agreement(stranger)  # the strangers' share still had room


async def test_someone_owing_a_newer_agreement_sees_it_without_the_newcomer_guide(
    databases: Databases,
) -> None:
    someone, lid = await ready_person(databases.app, has_accepted=False), new_lid()
    await connect_directly(databases.app, someone, lid)
    async with talk(databases.app) as chat:
        [renewal] = await chat.say(lid, "kopi 35rb")
    assert renewal.startswith(f"*{RENEWED['id'].format(version=CURRENT_VERSION)}*")
    assert renewal.endswith(SIGN_UP_ID.renew.format(agree="setuju"))
    assert NEWCOMER_ID.intro not in renewal
