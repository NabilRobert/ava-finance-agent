"""Who may still bring people into a business while Usaha is hidden (D131).

A business made since plans started can't invite anyone: no new link, and a link made
before can't be used to join either (a link made on the start day, before the setting
was typed in, would otherwise still let people in). A joiner already waiting can be turned
down but not let in (api/people.py: decide_joiner, bug 180). The business list says which are
open, so the web hides the invite button instead of letting it be refused. Whether a
business is "made since" comes from admission.is_newer_business, the same check the
limits use.
"""

import uuid
from datetime import date, datetime

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.people.businesses import invited_business
from ava.plans.admission import is_newer_business


async def is_invite_closed(
    connection: AsyncConnection, token: str, now: datetime, starts_on: date | None
) -> bool:
    """The link is live, but its business may not take new people yet."""
    business_id = await invited_business(connection, token, now)
    if business_id is None:
        return False  # joining says it's invalid, as before
    return await is_newer_business(connection, business_id, starts_on)


async def with_invites_open(
    connection: AsyncConnection, found: list[dict[str, str]], starts_on: date | None
) -> list[dict[str, str | bool]]:
    """Each of a person's businesses, with whether it can invite people."""
    shown: list[dict[str, str | bool]] = []
    for business in found:
        business_id = uuid.UUID(business["business_id"])
        is_closed = await is_newer_business(connection, business_id, starts_on)
        shown.append({**business, "invites_open": not is_closed})
    return shown
