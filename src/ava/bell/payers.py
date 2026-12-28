"""Who sent the proof an admin's notice is about, looked up when the bell is shown (D141).

The notice stores only the request's id, never a name: the name follows the Pembayaran
list's rule at the time it's read (payments/admin_list.py), so it shows only for someone
whose accepted agreement lets the admin see it (D48), and nobody who asked to be deleted.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity.overview import TAG_LENGTH
from ava.agreement import NAMES_SHOWN_FROM_VERSION
from ava.bell.kinds import NoticeValue
from ava.content.payment_tables import payment_requests
from ava.content.tables import users
from ava.metadata.vocabulary import OwnerKind
from ava.payments.admin_filters import NEWEST_VERSION
from ava.request.gates import not_pending


@dataclass(frozen=True)
class Payer:
    """The person behind a request, as the admin may see them."""

    tag: str  # the short tag Proses Yosan shows
    display_name: str | None  # None when their agreement hides it, or they have none
    username: str | None  # None when hidden, or their Telegram has no @name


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
) -> dict[str, Payer]:
    """The payer of each request named in `values`, by the request id as text. A request
    that's gone, or whose person is being deleted, is left out."""
    request_ids = _request_ids(values)
    if not request_ids:
        return {}
    rows = await connection.execute(
        select(
            payment_requests.c.request_id,
            payment_requests.c.user_id,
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
    payers: dict[str, Payer] = {}
    for row in rows.all():
        is_named = row.agreement_version >= NAMES_SHOWN_FROM_VERSION
        payers[str(row.request_id)] = Payer(
            tag=row.user_id.hex[:TAG_LENGTH],
            display_name=row.display_name if is_named else None,
            username=row.username if is_named else None,
        )
    return payers
