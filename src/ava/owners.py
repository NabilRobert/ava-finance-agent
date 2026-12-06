"""Whose a request is, what day it is for them (I2, phase 4) and their currency (D39)."""

import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.gates import Admission
from ava.metadata.records import Owner
from ava.owner_scope import owner_for
from ava.parsing.amount import Currency


def owner_of(admission: Admission) -> Owner:
    return owner_for(admission.user_id, admission.business_id)


async def owner_today(connection: AsyncConnection, user_id: uuid.UUID) -> date:
    """ "Today" where the person is, so "this month" means their month."""
    zone = await connection.scalar(select(users.c.time_zone).where(users.c.user_id == user_id))
    return datetime.now(ZoneInfo(zone or "UTC")).date()


async def owner_home_currency(connection: AsyncConnection, admission: Admission) -> Currency:
    """The currency plain digits are read in. A business ledger stays rupiah for now (D39)."""
    if admission.business_id is not None:
        return Currency.IDR
    stored = await connection.scalar(
        select(users.c.home_currency).where(users.c.user_id == admission.user_id)
    )
    return Currency(stored or Currency.IDR)
