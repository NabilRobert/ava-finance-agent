"""Made-up announcements and the people they reach, for the Pengumuman tests (D142)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal, TypedDict

import httpx
from sqlalchemy import select, update

from ava.agreement import CURRENT_VERSION
from ava.content.bell_tables import announcement_deliveries
from ava.content.tables import users

from ..conftest import Databases
from .ava_client import admin_headers
from .payments import add_payer, add_telegram, add_whatsapp
from .plans import add_paid_period

ANNOUNCEMENTS = "/v1/admin/announcements"
DAYS_AROUND = timedelta(days=15)  # the paid month runs this far to both sides of today
type Chat = Literal["telegram", "whatsapp", "none"]


class TextShown(TypedDict):
    title: str
    body: str


class TextsShown(TypedDict):
    id: TextShown
    en: TextShown | None
    ja: TextShown | None


class AnnouncementShown(TypedDict):
    announcement_id: str
    kind: str
    state: str
    updated_at: str
    published_at: str | None
    texts: TextsShown


def written(
    kind: str = "big", *, ends_at: datetime | None = None, english: bool = False
) -> dict[str, object]:
    texts: dict[str, object] = {"id": {"title": "Fitur baru", "body": "Coba di web."}}
    if english:
        texts["en"] = {"title": "New feature", "body": "Try it on the web."}
    return {
        "kind": kind,
        "texts": texts,
        "ends_at": None if ends_at is None else ends_at.isoformat(),
    }


async def owed_person(
    databases: Databases,
    chat: Chat = "telegram",
    *,
    version: int = CURRENT_VERSION,
    language: str = "id",
    is_paid: bool = True,
) -> uuid.UUID:
    """Someone owed announcements: let in, accepted agreement `version`, on `chat`. Not
    `is_paid`: their free month and extra days are over, so they are frozen for not paying."""
    person = (await add_payer(databases)).user_id
    if is_paid:
        await pay_for_a_month(databases, person)
    await add_telegram(databases, person, "Rina Contoh", version)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == person).values(language=language)
        )
        if chat != "telegram":
            await connection.execute(
                update(users).where(users.c.user_id == person).values(telegram_user_id=None)
            )
    if chat == "whatsapp":
        await add_whatsapp(databases, person)
    return person


async def pay_for_a_month(databases: Databases, user_id: uuid.UUID) -> None:
    today = datetime.now(UTC).date()
    await add_paid_period(databases, user_id, today - DAYS_AROUND, today + DAYS_AROUND)


async def draft(
    ava: httpx.AsyncClient, admin_id: uuid.UUID, body: dict[str, object]
) -> AnnouncementShown:
    response = await ava.post(
        ANNOUNCEMENTS, json={**body, "admin_user_id": str(admin_id)}, headers=admin_headers()
    )
    assert response.status_code == 201, response.text
    shown: AnnouncementShown = response.json()
    return shown


async def published(
    ava: httpx.AsyncClient, admin_id: uuid.UUID, body: dict[str, object]
) -> AnnouncementShown:
    made = await draft(ava, admin_id, body)
    path = f"{ANNOUNCEMENTS}/{made['announcement_id']}/publish"
    response = await ava.post(
        path, json={"updated_at": made["updated_at"]}, headers=admin_headers()
    )
    assert response.status_code == 200, response.text
    shown: AnnouncementShown = response.json()
    return shown


async def deliveries_of(databases: Databases, announcement_id: str) -> dict[uuid.UUID, str]:
    """Who it was queued for, and on which chat."""
    async with databases.owner.begin() as connection:
        rows = await connection.execute(
            select(announcement_deliveries.c.user_id, announcement_deliveries.c.channel).where(
                announcement_deliveries.c.announcement_id == uuid.UUID(announcement_id)
            )
        )
    return {row.user_id: row.channel for row in rows.all()}


async def freeze(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(frozen_at=datetime.now(UTC))
        )
