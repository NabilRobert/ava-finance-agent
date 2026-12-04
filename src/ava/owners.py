"""Whose a request is, and what day it is for them (I2, phase 4: dates in the owner's zone)."""

import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.gates import Admission
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind


def owner_of(admission: Admission) -> Owner:
    """A business request's records belong to the business, others to the person (I2)."""
    if admission.business_id is not None:
        return Owner(kind=OwnerKind.BUSINESS, owner_id=admission.business_id)
    return Owner(kind=OwnerKind.USER, owner_id=admission.user_id)


async def owner_today(connection: AsyncConnection, user_id: uuid.UUID) -> date:
    """ "Today" where the person is, so "this month" means their month."""
    zone = await connection.scalar(select(users.c.time_zone).where(users.c.user_id == user_id))
    return datetime.now(ZoneInfo(zone or "UTC")).date()
