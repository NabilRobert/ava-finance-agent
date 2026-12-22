"""The delete words in the WhatsApp chat (D89): a "ya" answers the newest question, so it
never deletes when it was meant to accept, or accepts when it was meant to delete (bug 70);
and only someone let in may use them, as the bot's /delete (bug 71)."""

from sqlalchemy import Table, func, select

from ava.agreement import CURRENT_VERSION
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import pending_deletions
from ava.metadata.vocabulary import ApprovalStatus
from bot import replies
from tests.conftest import Databases
from tests.support.whatsapp_fixtures import new_lid
from tests.support.whatsapp_people import connected_person, set_status
from tests.support.whatsapp_talk import is_agreement, talk
from whatsapp.limits import REPLIES_PER_MINUTE
from whatsapp.sign_up_lines import ID

BOT_ID = replies.LINES["id"]


async def _count(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return int(await connection.scalar(select(func.count()).select_from(table)) or 0)


async def _owing_the_agreement(databases: Databases) -> str:
    _, lid = await connected_person(databases.app, telegram_user_id=None, has_accepted=False)
    return lid


async def test_ya_after_the_delete_question_deletes_rather_than_accepts(
    databases: Databases,
) -> None:
    """Shown a newer agreement, then asked "delete everything?": "ya" deletes."""
    lid = await _owing_the_agreement(databases)
    async with talk(databases.app) as chat:
        shown = await chat.say(lid, "halo")
        await chat.say(lid, "hapus data")
        [answer] = await chat.say(lid, "ya")
    assert shown[0].endswith(ID.renew.format(agree="setuju"))  # the newer agreement
    assert answer.startswith(ID.deletion_pending.split("{")[0])
    assert await _count(databases, pending_deletions) == 1
    assert await _count(databases, agreement_acceptances) == 0


async def test_ya_after_the_agreement_accepts_rather_than_deletes(databases: Databases) -> None:
    """Asked "delete everything?", then shown the newer agreement: "ya" accepts."""
    lid = await _owing_the_agreement(databases)
    async with talk(databases.app) as chat:
        await chat.say(lid, "hapus data")
        shown = await chat.say(lid, "halo")
        accepted = await chat.say(lid, "ya")
    assert shown[0].endswith(ID.renew.format(agree="setuju"))
    assert accepted == [ID.accepted.format(version=CURRENT_VERSION)]
    assert await _count(databases, pending_deletions) == 0
    assert await _count(databases, agreement_acceptances) == 1


async def test_a_blocked_person_hears_nothing_even_for_the_delete_words(
    databases: Databases,
) -> None:
    """Block shuts the account, as on Telegram (D89): no reply, so none of the number's
    pace, and no deletion that would clear the way to sign up again (bug 71). Someone
    blocked who wants their data gone asks the operator."""
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    await set_status(databases.app, user_id, ApprovalStatus.DECLINED)
    async with talk(databases.app) as chat:
        heard = [await chat.say(lid, text) for text in ("hapus data", "ya", "urungkan")]
    assert heard == [[], [], []]
    assert chat.waha.sent_to == []
    assert await _count(databases, pending_deletions) == 0


async def test_a_blocked_person_uses_none_of_the_strangers_share(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    await set_status(databases.app, user_id, ApprovalStatus.DECLINED)
    async with talk(databases.app) as chat:
        for _ in range(REPLIES_PER_MINUTE):
            await chat.say(lid, "hapus data")
        strangers = [await chat.say(new_lid(), "halo") for _ in range(REPLIES_PER_MINUTE // 2)]
    assert all(is_agreement(heard) for heard in strangers)


async def test_someone_waiting_for_approval_hears_only_that(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    await set_status(databases.app, user_id, ApprovalStatus.PENDING)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, "hapus data")
    assert heard == [BOT_ID.still_waiting]


async def test_telegrams_delete_and_undo_commands_work_as_the_agreement_says(
    databases: Databases,
) -> None:
    """v7 tells everyone to undo with /undo, and WhatsApp people too (bug 79)."""
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
        await chat.say(lid, "/delete")
        await chat.say(lid, "ya")
        pending = await _count(databases, pending_deletions)
        await chat.say(lid, "/undo")
    assert (pending, await _count(databases, pending_deletions)) == (1, 0)
