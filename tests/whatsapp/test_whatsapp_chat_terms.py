"""Someone connected before WhatsApp's clauses existed (D90) is shown the clauses alone,
not told the agreement changed: they accepted the agreement already (bug 73)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, func, select, update

from ava.agreement import REQUIRED_VERSION
from ava.content.agreement_tables import agreement_acceptances
from ava.content.asset_tables import feature_choices
from ava.content.whatsapp_tables import whatsapp_accounts
from bot.agreement import RENEWED
from whatsapp.sign_up_lines import ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import ready_person
from ..support.whatsapp_talk import talk


async def _connected_before_the_clauses(databases: Databases) -> tuple[uuid.UUID, str]:
    """Approved, the newest agreement accepted, a WhatsApp connected, no clauses."""
    user_id, lid = await ready_person(databases.app, telegram_user_id=None), new_lid()
    async with databases.owner.begin() as connection:
        await connection.execute(
            whatsapp_accounts.insert().values(
                user_id=user_id, whatsapp_id=lid, connected_at=datetime.now(UTC)
            )
        )
    return user_id, lid


async def _count(databases: Databases, query: Select[int]) -> int:
    async with databases.owner.connect() as connection:
        return int(await connection.scalar(query) or 0)


async def test_owing_only_the_clauses_shows_them_under_their_own_heading(
    databases: Databases,
) -> None:
    _, lid = await _connected_before_the_clauses(databases)
    async with talk(databases.app) as chat:
        [notice] = await chat.say(lid, "kopi 35rb")
    heading = ID.terms_notice.split("\n")[0]
    assert notice.startswith(heading)
    assert ID.whatsapp_terms in notice
    assert RENEWED["id"].split("{")[0] not in notice  # not "the terms changed"


async def test_setuju_records_only_the_clauses_and_lets_them_in(databases: Databases) -> None:
    _, lid = await _connected_before_the_clauses(databases)
    acceptances = select(func.count()).select_from(agreement_acceptances)
    clauses = select(func.count()).where(feature_choices.c.feature == "whatsapp")
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        accepted = await chat.say(lid, "setuju")
        entry = await chat.say(lid, "kopi 35rb")
    assert accepted == [ID.terms_accepted]
    assert await _count(databases, acceptances) == 1  # the one they had: no new row
    assert await _count(databases, clauses) == 1
    assert "Rp35.000" in entry[-1]  # a draft, after yesterday's summary


async def test_setuju_to_the_clauses_leaves_an_older_agreement_as_it_was(
    databases: Databases,
) -> None:
    """On an older version that still counts: the clauses' "setuju" is no newer agreement
    (bug 126: it had recorded the current one too)."""
    user_id, lid = await _connected_before_the_clauses(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(agreement_acceptances)
            .where(agreement_acceptances.c.user_id == user_id)
            .values(version=REQUIRED_VERSION)
        )
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        assert await chat.say(lid, "setuju") == [ID.terms_accepted]
    async with databases.owner.connect() as connection:
        versions = await connection.scalars(select(agreement_acceptances.c.version))
        assert list(versions) == [REQUIRED_VERSION]
