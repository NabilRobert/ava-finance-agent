"""What the admin hears when a proof arrives (D141): one Telegram message and one notice on
their bell for the first proof of each try, and the count beside Pembayaran in the menu.

The message says who pays, by the Pembayaran list's own rule (payer_names.py), how much and
for how long, with a link to the page. It never holds the proof or the bank details. It goes
after the person has their answer, so a slow or failing Telegram never costs them the upload.

The message can hold a name, so it is never logged: with no bot token there is nothing to
send, and a failure is logged with its type only.
"""

import asyncio
import logging
from typing import Final

from aiogram.exceptions import TelegramAPIError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.ask.answer_tables import money
from ava.bell.kinds import NoticeKind
from ava.bell.person_notices import add_notice
from ava.content.payment_tables import payment_requests
from ava.content.tables import users
from ava.metadata.vocabulary import OwnerKind
from ava.payments.admin_filters import PaymentChannel
from ava.payments.payer_names import ShownPayer, payer_of, tag_of
from ava.payments.requests import PlanRequest
from ava.payments.vocabulary import RequestState
from ava.request.gates import not_pending
from pipeline.alerts import Alerts

log = logging.getLogger(__name__)

PAYMENTS_PAGE: Final = "/admin/payments"
CHANNEL_WORDS: Final[dict[PaymentChannel, str]] = {
    "telegram": "on Telegram",
    "whatsapp": "on WhatsApp",
    "web": "on the web",
}


def alert_text(
    request: PlanRequest, payer: ShownPayer, channel: PaymentChannel, web_url: str
) -> str:
    """Plain text: nothing in it can turn into markup."""
    length = "1 month" if request.months == 1 else f"{request.months} months"
    amount = money(request.amount_minor, request.currency)
    return (
        f"💰 Proof of payment from {_who(payer, channel)}: "
        f"{request.plan.capitalize()}, {length}, {amount}.\n"
        f"Check it: {web_url.rstrip('/')}{PAYMENTS_PAGE}"
    )


def _who(payer: ShownPayer, channel: PaymentChannel) -> str:
    if payer.display_name is None:
        return f"#{payer.tag} {CHANNEL_WORDS[channel]}"
    name = " ".join(payer.display_name.split())  # a line break in it can't fake a line here
    handle = "" if payer.username is None else f"@{payer.username}, "
    return f"{name} ({handle}#{payer.tag})"


async def tell_admin(
    engine: AsyncEngine, alerts: Alerts | None, request: PlanRequest, web_url: str
) -> None:
    """Sends the message; whatever goes wrong is logged by its type and dropped. `alerts`
    None: this server has no bot token or admin id."""
    if alerts is None:
        log.warning("payment_alert_not_sent: TELEGRAM_BOT_TOKEN or AVA_ADMIN_TELEGRAM_ID is unset")
        return
    try:
        async with engine.connect() as connection:
            found = await payer_of(connection, request.request_id)
        if found is not None:
            # In a thread: the shared sender is a plain function that waits for Telegram.
            await asyncio.to_thread(alerts.send, alert_text(request, *found, web_url))
    except (SQLAlchemyError, TelegramAPIError, OSError, TimeoutError) as error:
        log.warning("payment_alert_failed error_type=%s", type(error).__name__)


async def ring_admin(
    connection: AsyncConnection, admin_telegram_id: int, request: PlanRequest
) -> None:
    """The notice on the admin's own bell, which names the payer only when it is read
    (bell/payers.py). Nothing while the admin has no account."""
    admin_id = await connection.scalar(
        select(users.c.user_id).where(users.c.telegram_user_id == admin_telegram_id)
    )
    if admin_id is None:
        return
    values = {
        "request_id": str(request.request_id),
        "tag": tag_of(request.user_id),
        "months": request.months,
        "amount_minor": request.amount_minor,
        "currency": request.currency,
    }
    await add_notice(connection, admin_id, NoticeKind.PROOF_WAITING, values)


async def count_waiting_proofs(connection: AsyncConnection) -> int:
    """How many requests wait for Setujui or Tolak: the badge's number."""
    found = await connection.scalar(
        select(func.count()).where(
            payment_requests.c.state == RequestState.PROOF_SENT,
            not_pending(OwnerKind.USER, payment_requests.c.user_id),
        )
    )
    return found or 0
