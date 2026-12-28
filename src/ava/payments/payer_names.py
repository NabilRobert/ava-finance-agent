"""Who made a payment request, as the admin may see them: for the message that says a proof has
arrived. Which names show is the one shared rule (ava/people/shown_names.py)."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.content.tables import users
from ava.metadata.vocabulary import OwnerKind
from ava.payments.admin_filters import CHANNEL, NEWEST_VERSION, PaymentChannel
from ava.people.shown_names import ShownName, shown_name
from ava.request.gates import not_pending


async def payer_of(
    connection: AsyncConnection, request_id: uuid.UUID
) -> tuple[ShownName, PaymentChannel] | None:
    """Who made this request, and where Yosan answers them; None once they asked to be
    deleted."""
    row = (
        await connection.execute(
            select(
                users.c.user_id,
                users.c.yosan_username,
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
    payer = shown_name(
        row.user_id,
        row.yosan_username,
        row.display_name,
        row.username,
        row.agreement_version,
    )
    return payer, row.channel
