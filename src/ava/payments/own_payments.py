"""A person's own payments (D132): what they signed up and paid for, newest first, with the
proofs they sent. Only for reading, and never with the account to pay to.

A sign-up cancelled before any proof was sent isn't here: nothing was paid.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from sqlalchemy import or_
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.payments.admin_filters import PaymentStanding, older_than, standing_on
from ava.payments.proofs import ProofShown, proofs_of
from ava.payments.requests import PlanRequest, request_from, requests_with_days, settle_started
from ava.payments.vocabulary import RequestState
from ava.request.owners import person_zone

PAGE_SIZE: Final = 20


@dataclass(frozen=True)
class OwnPayment:
    request: PlanRequest
    standing: PaymentStanding | None  # by their own day; None unless its state is active
    proofs: list[ProofShown]  # oldest first; empty: none was sent, or they are removed

    @property
    def is_proof_removed(self) -> bool:
        """They sent one, and its year is over (proof_files.py: purge_proofs)."""
        return self.request.proof_sent_at is not None and not self.proofs


@dataclass(frozen=True)
class OwnPayments:
    items: list[OwnPayment]
    next: uuid.UUID | None  # the last item's id, to ask for older ones; None at the end


async def own_payments(
    connection: AsyncConnection, user_id: uuid.UUID, before: uuid.UUID | None, now: datetime
) -> OwnPayments:
    """One page. `before` is the last payment already seen; None starts at the newest."""
    await settle_started(connection, now, user_id)
    today = now.astimezone(await person_zone(connection, user_id)).date()
    rows = (
        await connection.execute(
            requests_with_days()
            .add_columns(standing_on(today).label("standing"))
            .where(
                payment_requests.c.user_id == user_id,
                or_(
                    payment_requests.c.state != RequestState.CANCELLED,
                    payment_requests.c.proof_sent_at.is_not(None),
                ),
                *older_than(before),
            )
            .order_by(payment_requests.c.created_at.desc(), payment_requests.c.request_id.desc())
            .limit(PAGE_SIZE + 1)  # one more says whether there is a next page
        )
    ).all()
    shown = rows[:PAGE_SIZE]
    proofs = await proofs_of(connection, [row.request_id for row in shown])
    items = [
        OwnPayment(request_from(row), row.standing, proofs.get(row.request_id, [])) for row in shown
    ]
    return OwnPayments(items, items[-1].request.request_id if len(rows) > PAGE_SIZE else None)
