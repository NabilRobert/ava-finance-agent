"""Who sent the proof an admin's notice is about, looked up when the bell is shown (D141).

The notice stores only the request's id, never a name: the name follows the Pembayaran
list's rule at the time it's read (people/shown_names.py: shown_name), so each name shows
only from the agreement version that lets the admin see it (D48, D144), and nobody who asked
to be deleted is named.
"""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.bell.kinds import NoticeValue
from ava.content.payment_tables import payment_requests
from ava.content.tables import users
from ava.metadata.vocabulary import OwnerKind
from ava.payments.admin_filters import NEWEST_VERSION
from ava.people.shown_names import ShownName, shown_name
from ava.request.gates import not_pending


def _request_ids(values: Sequence[dict[str, NoticeValue]]) -> list[uuid.UUID]:
    found: list[uuid.UUID] = []
    for each in values:
        stored = each.get("request_id")
        if not isinstance(stored, str):
            continue
        try:
            found.append(uuid.UUID(stored))
        except ValueError:
            continue
    return found


async def payers_of(
    connection: AsyncConnection, values: Sequence[dict[str, NoticeValue]]
) -> dict[str, ShownName]:
    """The payer of each request named in `values`, by the request id as text. A request
    that's gone, or whose person is being deleted, is left out."""
    request_ids = _request_ids(values)
    if not request_ids:
        return {}
    rows = await connection.execute(
        select(
            payment_requests.c.request_id,
            payment_requests.c.user_id,
            users.c.yosan_username,
            users.c.display_name,
            users.c.username,
            NEWEST_VERSION.label("agreement_version"),
        )
        .join(users, users.c.user_id == payment_requests.c.user_id)
        .where(
            payment_requests.c.request_id.in_(request_ids),
            not_pending(OwnerKind.USER, payment_requests.c.user_id),
        )
    )
    payers: dict[str, ShownName] = {}
    for row in rows.all():
        payers[str(row.request_id)] = shown_name(
            row.user_id, row.yosan_username, row.display_name, row.username, row.agreement_version
        )
    return payers
