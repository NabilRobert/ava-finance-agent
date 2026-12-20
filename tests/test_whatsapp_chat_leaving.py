"""The delete words in the WhatsApp chat (D89): a "ya" answers the newest question, so it
never deletes when it was meant to accept, or accepts when it was meant to delete (bug 70)."""

from sqlalchemy import Table, func, select

from ava.agreement import CURRENT_VERSION
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import pending_deletions
from tests.conftest import Databases
from tests.whatsapp_people import connected_person
from tests.whatsapp_talk import talk
from whatsapp.sign_up_lines import ID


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
