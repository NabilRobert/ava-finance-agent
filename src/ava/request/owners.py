"""Whose a request is, what day it is for them (I2, phase 4), their currency (D39) and
the language a question of theirs is answered in."""

import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.database.owner_scope import owner_for
from ava.languages import detected_language
from ava.metadata.records import Owner
from ava.offered_languages import is_offered, offered_or_fallback
from ava.parsing.amount import Currency
from ava.request.gates import Admission


def owner_of(admission: Admission) -> Owner:
    return owner_for(admission.user_id, admission.business_id)


async def question_language(connection: AsyncConnection, user_id: uuid.UUID, question: str) -> str:
    """The question's language, or the person's own when it is too short to tell
    ("aset saya?") or in a language no longer offered: a Japanese question is still read,
    and answered in the person's language (D154). English only when neither is known."""
    found = detected_language(question)
    if is_offered(found):
        return str(found)
    return await saved_language(connection, user_id)


async def saved_language(connection: AsyncConnection, user_id: uuid.UUID) -> str:
    """The person's own language; English when it isn't one Yosan offers (D154), though it
    stays saved."""
    saved = await connection.scalar(select(users.c.language).where(users.c.user_id == user_id))
    return offered_or_fallback(saved)


async def person_zone(connection: AsyncConnection, user_id: uuid.UUID) -> ZoneInfo:
    zone = await connection.scalar(select(users.c.time_zone).where(users.c.user_id == user_id))
    return ZoneInfo(zone or "UTC")


async def owner_today(connection: AsyncConnection, user_id: uuid.UUID) -> date:
    """ "Today" where the person is, so "this month" means their month."""
    return datetime.now(await person_zone(connection, user_id)).date()


async def owner_now(connection: AsyncConnection, user_id: uuid.UUID) -> datetime:
    """This moment on the person's own clock, so an entry's time is the one they saw."""
    return datetime.now(await person_zone(connection, user_id))


async def owner_home_currency(connection: AsyncConnection, admission: Admission) -> Currency:
    """The currency plain digits are read in. A business ledger stays rupiah for now (D39)."""
    if admission.business_id is not None:
        return Currency.IDR
    return await home_currency_of(connection, admission.user_id) or Currency.IDR


async def home_currency_of(connection: AsyncConnection, user_id: uuid.UUID) -> Currency | None:
    """A person's home currency, or None if there is no such person."""
    stored = await connection.scalar(
        select(users.c.home_currency).where(users.c.user_id == user_id)
    )
    return None if stored is None else Currency(stored)


async def set_home_currency(
    connection: AsyncConnection, user_id: uuid.UUID, currency: Currency
) -> bool:
    """Changes only how new entries are read; past entries keep their currency (D39)."""
    result = await connection.execute(
        update(users).where(users.c.user_id == user_id).values(home_currency=currency)
    )
    return result.rowcount > 0
