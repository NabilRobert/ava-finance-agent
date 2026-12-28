"""How the admin sees who pays (D48): one rule, for the Pembayaran list and for the message
that says a proof has arrived.

The short tag is always shown. The name and the @username are shown only when the agreement
the person accepted says that the admin sees them.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity.overview import TAG_LENGTH
from ava.agreement import NAMES_SHOWN_FROM_VERSION
from ava.content.payment_tables import payment_requests
from ava.content.tables import users
from ava.metadata.vocabulary import OwnerKind
from ava.payments.admin_filters import CHANNEL, NEWEST_VERSION, PaymentChannel
from ava.request.gates import not_pending


@dataclass(frozen=True)
class ShownPayer:
    tag: str  # the short tag Proses Yosan shows
    display_name: str | None  # None when the agreement they accepted hides it, or they have none
    username: str | None  # None when hidden, or their Telegram has no @name


def tag_of(user_id: uuid.UUID) -> str:
    return user_id.hex[:TAG_LENGTH]


def shown_payer(
    user_id: uuid.UUID, display_name: str | None, username: str | None, agreement_version: int
) -> ShownPayer:
    """What the admin may see of these. A None name or username: they have none."""
    if agreement_version < NAMES_SHOWN_FROM_VERSION:
        return ShownPayer(tag_of(user_id), None, None)
    return ShownPayer(tag_of(user_id), display_name, username)


async def payer_of(
    connection: AsyncConnection, request_id: uuid.UUID
) -> tuple[ShownPayer, PaymentChannel] | None:
    """Who made this request, and where Yosan answers them; None once they asked to be
    deleted."""
    row = (
        await connection.execute(
            select(
                users.c.user_id,
                users.c.display_name,
                users.c.username,
                NEWEST_VERSION.label("agreement_version"),
                CHANNEL.label("channel"),
            )
            .select_from(payment_requests)
            .join(users, users.c.user_id == payment_requests.c.user_id)
            .where(
                payment_requests.c.request_id == request_id,
                not_pending(OwnerKind.USER, payment_requests.c.user_id),
            )
        )
    ).first()
    if row is None:
        return None
    payer = shown_payer(row.user_id, row.display_name, row.username, row.agreement_version)
    return payer, row.channel
