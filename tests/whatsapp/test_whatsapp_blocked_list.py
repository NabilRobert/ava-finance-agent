"""A deleted blocked person can't come back through WhatsApp (D91, D89): their chat, or a
new chat on their phone, hears nothing, and neither signing up nor connecting opens one."""

import base64
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select

from ava.agreement import CURRENT_VERSION
from ava.content.tables import users
from ava.deletion.blocked_list import blocked_list_key
from ava.deletion.owners import DeletionLists, purge_due_deletions
from ava.entries.file_store import FileStore
from ava.people.approvals import block_person
from ava.whatsapp.terms import NOTICE_VERSION

from ..conftest import Databases
from ..support.ava_client import MASTER_KEY, headers
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import ready_person
from ..support.whatsapp_talk import Talk, talk

PHONE = "628123450000"
AFTER_THE_BLOCK = timedelta(days=8)  # Block deletes a week later (D91)


async def _people(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return int(await connection.scalar(select(func.count()).select_from(users)) or 0)


async def _blocked_and_purged(chat: Talk, databases: Databases, tmp_path: Path, lid: str) -> None:
    """Signed up in the chat with PHONE, blocked by the admin, deleted by the purge."""
    chat.waha.pair(lid, PHONE)
    await chat.say(lid, "halo")
    await chat.say(lid, "setuju")
    await _purge_blocked(chat, databases, tmp_path)


async def _purge_blocked(chat: Talk, databases: Databases, tmp_path: Path) -> None:
    """The chat's first newcomer, blocked by the admin and deleted by the purge."""
    user_id = chat.newcomers.told[0]
    async with databases.app.begin() as connection:
        await block_person(connection, uuid.UUID(user_id), datetime.now(UTC))
    later = datetime.now(UTC) + AFTER_THE_BLOCK
    key = blocked_list_key(base64.b64decode(MASTER_KEY))
    run = await purge_due_deletions(
        databases.owner, later, FileStore(tmp_path), lists=DeletionLists(key)
    )
    assert len(run.deleted) == 1


async def test_a_deleted_blocked_persons_chat_hears_nothing_and_opens_nothing(
    databases: Databases, tmp_path: Path
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _blocked_and_purged(chat, databases, tmp_path, lid)
        heard = [await chat.say(lid, text) for text in ("halo", "setuju", "ya")]
    assert heard == [[], [], []]
    assert await _people(databases) == 0


async def test_their_phone_on_a_new_whatsapp_id_hears_nothing_either(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk(databases.app) as chat:
        await _blocked_and_purged(chat, databases, tmp_path, new_lid())
        again = new_lid()
        chat.waha.pair(again, PHONE)
        heard = await chat.say(again, "halo")
    assert heard == []


async def test_they_cant_connect_someone_elses_account_either(
    databases: Databases, tmp_path: Path
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _blocked_and_purged(chat, databases, tmp_path, lid)
        friend = await ready_person(databases.app)
        heard = await chat.say(lid, f"HUBUNGKAN {await chat.new_code(friend)}")
        confirmed = await chat.ava.post(
            "/v1/whatsapp/confirmations", json={"whatsapp_id": lid}, headers=headers()
        )
    assert heard == []
    assert confirmed.status_code == 410


async def test_ava_refuses_their_sign_up_even_after_a_summary_was_shown(
    databases: Databases, tmp_path: Path
) -> None:
    """The service's silence comes first; Ava's refusal is the backstop for a summary shown
    before the purge listed them."""
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _blocked_and_purged(chat, databases, tmp_path, lid)
        body = {
            "whatsapp_id": lid,
            "phone": PHONE,
            "accepted_version": CURRENT_VERSION,
            "terms_version": NOTICE_VERSION,
            "language": "id",
        }
        signed = await chat.ava.post("/v1/whatsapp/sign-ups", json=body, headers=headers())
    assert signed.json() == {"status": "blocked", "user_id": None}
    assert await _people(databases) == 0


async def test_a_summary_shown_before_the_purge_opens_nothing_after_it(
    databases: Databases, tmp_path: Path
) -> None:
    """A new chat on their phone saw the summary while they were still only blocked; by its
    "setuju" the purge has listed them, so nothing opens and nothing is said."""
    lid, again = new_lid(), new_lid()
    async with talk(databases.app) as chat:
        chat.waha.pair(lid, PHONE)
        chat.waha.pair(again, PHONE)
        await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
        shown = await chat.say(again, "halo")
        await _purge_blocked(chat, databases, tmp_path)
        heard = await chat.say(again, "setuju")
    assert shown != [] and heard == []
    assert await _people(databases) == 0


async def test_a_connect_claimed_before_the_purge_is_refused_after_it(
    databases: Databases, tmp_path: Path
) -> None:
    """WhatsApp gave no phone with the code, then gives the listed one with the "ya"."""
    lid, again = new_lid(), new_lid()
    async with talk(databases.app) as chat:
        chat.waha.pair(lid, PHONE)
        await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
        friend = await ready_person(databases.app)
        await chat.say(again, f"HUBUNGKAN {await chat.new_code(friend)}")
        await _purge_blocked(chat, databases, tmp_path)
        confirmed = await chat.ava.post(
            "/v1/whatsapp/confirmations",
            json={"whatsapp_id": again, "phone": PHONE},
            headers=headers(),
        )
    assert confirmed.status_code == 410
