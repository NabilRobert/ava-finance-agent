"""Someone paying for a plan in a chat (D133, D134), for both chats' tests. Made-up people
and a made-up account to pay to."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update

from ava.content.chat_tables import chat_messages
from ava.content.payment_tables import payment_proofs, payment_requests
from ava.content.tables import entry_drafts, users
from ava.payments.activation import activate
from ava.payments.decisions import approve, mark_returned, reject, undo
from ava.payments.requests import PlanRequest, cancel, newest_request

from ..conftest import Databases
from .payments import (
    FAKE_CONTACT,
    STARTS_ON,
    Payer,
    approved,
    set_contact_number,
    signed_up,
    with_a_proof,
)
from .whatsapp_people import add_email

REASON = "Nominalnya kurang Rp1.000 {cek}"  # braces, which must come through as typed


class PayingPerson:
    def __init__(self, databases: Databases, user_id: uuid.UUID) -> None:
        self.databases, self.payer = databases, Payer(user_id)
        self.is_email_set = False

    async def has_email(self) -> None:
        """Signing up needs one on the account. Asked again, the first one stays."""
        if self.is_email_set:
            return
        self.is_email_set, user_id = True, self.payer.user_id
        await add_email(self.databases.app, user_id, f"{user_id.hex}@example.test")

    async def has_username(self, username: str | None) -> None:
        """Signing up needs a Yosan username too (D144); None takes it away."""
        async with self.databases.owner.begin() as connection:
            await connection.execute(
                update(users)
                .where(users.c.user_id == self.payer.user_id)
                .values(yosan_username=username)
            )

    async def has_contact_number(self, number: str | None) -> None:
        """Signing up needs one too (D153); None takes it away."""
        await set_contact_number(self.databases, self.payer.user_id, number)

    async def can_sign_up(self) -> None:
        """An email, a made-up username and a contact number, so the sign-up goes on."""
        await self.has_email()
        await self.has_username(f"p{self.payer.user_id.hex[:12]}")
        await self.has_contact_number(FAKE_CONTACT)

    async def signs_up(self) -> PlanRequest:
        await self.can_sign_up()
        return await signed_up(self.databases, self.payer, datetime.now(UTC))

    async def signs_up_and_cancels(self) -> None:
        now = datetime.now(UTC)
        await signed_up(self.databases, self.payer, now)
        async with self.databases.app.begin() as connection:
            await cancel(connection, self.payer.user_id, now)

    async def requests(self) -> int:
        """How many sign-ups they ever made, cancelled ones too."""
        async with self.databases.owner.connect() as connection:
            return await connection.scalar(select(func.count()).select_from(payment_requests)) or 0

    async def is_approved(self) -> str:
        """Paid and approved: the code they were given."""
        await self.can_sign_up()
        code = (await approved(self.databases, self.payer, datetime.now(UTC))).code
        assert code is not None
        return code

    async def is_on(self) -> None:
        """Paid, approved and switched on with the web's button."""
        await self.is_approved()
        await self.switches_on()

    async def switches_on(self) -> None:
        """Presses Aktifkan on the web, once approved."""
        async with self.databases.app.begin() as connection:
            await activate(connection, self.payer.user_id, None, datetime.now(UTC), STARTS_ON)

    async def newest(self) -> PlanRequest:
        async with self.databases.app.connect() as connection:
            request = await newest_request(connection, self.payer.user_id)
        assert request is not None
        return request

    async def paid_days(self) -> tuple[str, str]:
        """The newest request's first and last paid day, as Ava's answers write them."""
        request = await self.newest()
        assert request.first_day is not None and request.last_day is not None
        return request.first_day.isoformat(), request.last_day.isoformat()

    async def is_undone(self) -> None:
        request = await self.newest()
        async with self.databases.app.begin() as connection:
            await undo(connection, request.request_id, datetime.now(UTC), STARTS_ON)

    async def is_returned(self, now: datetime) -> None:
        """The admin sent money back for the newest request."""
        request = await self.newest()
        async with self.databases.app.begin() as connection:
            await mark_returned(connection, request.request_id, now)

    async def has_sent_a_proof(self) -> None:
        await self.can_sign_up()
        await with_a_proof(self.databases, self.payer, datetime.now(UTC))

    async def is_rejected(self) -> None:
        await self.can_sign_up()
        now = datetime.now(UTC)
        request = await with_a_proof(self.databases, self.payer, now)
        async with self.databases.app.begin() as connection:
            await reject(connection, request.request_id, REASON, now, STARTS_ON)

    async def is_approved_after(self, request: PlanRequest) -> None:
        """The admin approves a request the chat already holds."""
        async with self.databases.app.begin() as connection:
            await approve(connection, request.request_id, datetime.now(UTC), STARTS_ON)

    async def state(self) -> str:
        async with self.databases.owner.connect() as connection:
            return str(
                await connection.scalar(
                    select(payment_requests.c.state).where(
                        payment_requests.c.user_id == self.payer.user_id
                    )
                )
            )

    async def proofs(self) -> int:
        async with self.databases.owner.connect() as connection:
            return await connection.scalar(select(func.count()).select_from(payment_proofs)) or 0

    async def kept_texts(self) -> int:
        """Rows that could hold what was typed: chat messages and drafts."""
        async with self.databases.owner.connect() as connection:
            messages = await connection.scalar(select(func.count()).select_from(chat_messages))
            drafts = await connection.scalar(select(func.count()).select_from(entry_drafts))
        return (messages or 0) + (drafts or 0)


def another_code(code: str) -> str:
    """A well-formed code that isn't this one."""
    return "12345" if code != "12345" else "12346"
