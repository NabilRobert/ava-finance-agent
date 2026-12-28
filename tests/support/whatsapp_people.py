"""People for the WhatsApp tests: approved, the agreement accepted, with or without Telegram."""

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.agreement import CURRENT_VERSION
from ava.agreement.acceptance import record_acceptance
from ava.content.account_tables import account_emails
from ava.content.tables import ledger_entries, users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.metadata.vocabulary import AgreementChannel, ApprovalStatus
from ava.whatsapp.terms import NOTICE_VERSION, accept_whatsapp_terms
from bot.language import Language
from bot.username_lines import USERNAME_LINES

from .whatsapp_fixtures import new_lid

TELEGRAM_ID = 4242
JOINED_DAYS_AGO = 7  # before yesterday, so yesterday's summary is theirs to get


async def ready_person(
    engine: AsyncEngine,
    telegram_user_id: int | None = TELEGRAM_ID,
    username: str | None = "rina",
    language: str | None = "id",
    has_accepted: bool = True,
) -> uuid.UUID:
    """Someone let in a week ago: approved and, unless told otherwise, the newest agreement
    accepted."""
    user_id, now = uuid.uuid4(), datetime.now(UTC)
    async with engine.begin() as connection:
        await connection.execute(
            users.insert().values(
                user_id=user_id,
                created_at=now - timedelta(days=JOINED_DAYS_AGO),
                telegram_user_id=telegram_user_id,
                display_name="Rina",
                username=username,
                language=language,
                setup_done_at=now,
                # Chosen, so the chats don't ask for one (D144); username tests clear it.
                yosan_username=f"r{user_id.hex[:12]}",
            )
        )
        if has_accepted:
            await record_acceptance(connection, user_id, CURRENT_VERSION, AgreementChannel.BOT, now)
    return user_id


async def add_email(engine: AsyncEngine, user_id: uuid.UUID, email: str) -> None:
    """A verified sign-in email, as sign-in's email screens keep it (D74)."""
    async with engine.begin() as connection:
        await connection.execute(
            account_emails.insert().values(
                user_id=user_id, email=email, email_key=email.lower(), verified_at=datetime.now(UTC)
            )
        )


async def set_status(engine: AsyncEngine, user_id: uuid.UUID, status: ApprovalStatus) -> None:
    async with engine.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(approval_status=status)
        )


async def connect_directly(
    engine: AsyncEngine, user_id: uuid.UUID, whatsapp_id: str, phone: str | None = None
) -> None:
    """A WhatsApp already connected, without the code's round trip: WhatsApp's clauses
    accepted, as "ya" accepts them (D90)."""
    now = datetime.now(UTC)
    async with engine.begin() as connection:
        await connection.execute(
            whatsapp_accounts.insert().values(
                user_id=user_id, whatsapp_id=whatsapp_id, phone=phone, connected_at=now
            )
        )
        await accept_whatsapp_terms(connection, user_id, NOTICE_VERSION, now)


async def connected_person(
    engine: AsyncEngine, telegram_user_id: int | None = TELEGRAM_ID, has_accepted: bool = True
) -> tuple[uuid.UUID, str]:
    """A ready person with a WhatsApp chat connected: their id and the chat's LID."""
    user_id = await ready_person(
        engine, telegram_user_id=telegram_user_id, has_accepted=has_accepted
    )
    lid = new_lid()
    await connect_directly(engine, user_id, lid)
    return user_id, lid


async def whatsapp_id_of(engine: AsyncEngine, user_id: uuid.UUID) -> str | None:
    async with engine.connect() as connection:
        return await connection.scalar(
            select(whatsapp_accounts.c.whatsapp_id).where(whatsapp_accounts.c.user_id == user_id)
        )


async def spent_on(owner_engine: AsyncEngine, user_id: uuid.UUID, day: date) -> None:
    """A coffee saved on `day`; written as the owner, past row-level security."""
    async with owner_engine.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name="kopi",
                amount_minor=35_000,
                currency="IDR",
                direction="spending",
                occurred_on=day,
                category="Makan",
            )
        )


def before_the_username_question(texts: list[str], language: Language) -> list[str]:
    """The reply without its last text, which must be the username question (D144): someone
    new hears it under the welcome."""
    notice_start = USERNAME_LINES[language].notice.split("{suggestion}")[0]
    assert texts[-1].startswith(notice_start), texts
    return texts[:-1]
