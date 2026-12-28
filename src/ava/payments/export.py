"""A person's plan payments in their export (D133): `paket.csv`, one row per sign-up.

Their proofs are left out, and so are the codes, which are of no use anywhere else.
"""

import csv
import io
import uuid
from typing import Final

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.payments.requests import PlanRequest, request_from, requests_with_days

PAYMENTS_FILE: Final = "paket.csv"
HEADER: Final = (
    "signed_up_at",
    "plan",
    "months",
    "amount",
    "currency",
    "state",
    "first_day",
    "last_day",
    "returned_at",
)


async def payments_file(connection: AsyncConnection, user_id: uuid.UUID) -> str | None:
    """The CSV, oldest first; None for someone who never signed up for a paid plan."""
    rows = await connection.execute(
        requests_with_days()
        .where(payment_requests.c.user_id == user_id)
        .order_by(payment_requests.c.created_at)
    )
    requests = [request_from(row) for row in rows]
    if not requests:
        return None
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(HEADER)
    writer.writerows(_line(request) for request in requests)
    return output.getvalue()


def _line(request: PlanRequest) -> tuple[object, ...]:
    """Every field is Yosan's own, so none needs a spreadsheet's formula guard."""
    return (
        request.created_at.isoformat(timespec="minutes"),
        request.plan.value,
        request.months,
        request.amount_minor,
        request.currency,
        request.state.value,
        request.first_day or "",
        request.last_day or "",
        "" if request.returned_at is None else request.returned_at.isoformat(timespec="minutes"),
    )
