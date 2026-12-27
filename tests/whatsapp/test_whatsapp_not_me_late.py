""" "bukan saya" answered after its question closed, by a restart or a day (bug 143). The
question lives in memory and the notice is already marked told, so the reply can't know a
notice was sent: it must not say nothing happened, and it must give a way to act. It still
signs nobody out unasked."""

import re
from pathlib import Path

from sqlalchemy import select

from ava.content.tables import users
from whatsapp.lines import LINES

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk
from .test_whatsapp_signin_notice import SIGNED_IN_AT, TOLD

ACCOUNT_PAGE_TEXTS = Path(__file__).parents[2] / "web" / "src" / "i18n"


def _page_label(language: str, key: str) -> str:
    """The Account page's own label, so the chat quotes what the person will see."""
    found = re.search(
        rf"\n\s+{key}: '([^']+)'", (ACCOUNT_PAGE_TEXTS / language / "email.ts").read_text()
    )
    assert found is not None, f"{key} missing from {language}/email.ts"
    return found.group(1)


async def test_bukan_saya_after_a_restart_gives_a_way_to_act_and_signs_nobody_out(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with databases.owner.begin() as connection:
        await connection.execute(
            users.update()
            .where(users.c.user_id == user_id)
            .values(signin_notice_due_at=SIGNED_IN_AT, time_zone="Asia/Jakarta")
        )
    async with talk(databases.app) as chat:
        assert TOLD in await chat.say(lid, "bantuan")
    async with talk(databases.app) as restarted:  # the open question is forgotten
        answered = await restarted.say(lid, "bukan saya")
    ended = select(users.c.sessions_valid_after).where(users.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        assert await connection.scalar(ended) is None  # nobody signed out unasked
    assert answered == [LINES["id"].not_me_unasked.format(web="web")]
    assert "Tidak ada perubahan" not in answered[0]  # no claim that nothing happened
    for language in ("id", "en", "ja"):
        line = LINES[language].not_me_unasked
        assert _page_label(language, "signOutAll") in line
        assert _page_label(language, "removeEmail") in line
