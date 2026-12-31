"""A reply whose summary or notices can't be read still goes out, without them (bug 200).

That failure answered the webhook 500, so WAHA sent the message again: a saved entry's "ya"
then heard "no draft waits". Now the answer goes, and notices not read stay owed.
"""

from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import func, select

from ava.bell.announcement_rows import AnnouncementText, AnnouncementTexts
from ava.bell.drafts import DraftChoice, create_draft
from ava.bell.publishing import publish
from ava.bell.vocabulary import AnnouncementKind
from ava.content.tables import ledger_entries
from ava_client.whatsapp import WhatsApp
from whatsapp.lines import ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_message_id, text_event
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

ANNOUNCED = "Yosan istirahat 30 menit."


def _failing(monkeypatch: pytest.MonkeyPatch, lookup: str) -> Callable[[int], None]:
    """Makes WhatsApp.<lookup> fail the next n times it is asked."""
    real = getattr(WhatsApp, lookup)
    failures: list[Exception] = []

    async def failing(self: WhatsApp, user_id: str) -> object:
        if failures:
            raise failures.pop()
        return await real(self, user_id)

    monkeypatch.setattr(WhatsApp, lookup, failing)
    return lambda times: failures.extend(httpx.ConnectError("Ava blipped") for _ in range(times))


async def test_a_save_whose_summary_cant_be_read_is_answered_and_saved_once(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    fail_next = _failing(monkeypatch, "first_summary")
    user_id, lid = await connected_person(databases.app)
    ya = text_event(lid, "ya", message_id=new_message_id())
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 25rb")
        fail_next(2)  # the tip's check before the save, then the reply's
        saved_card = await chat.send(ya)
        redelivered = await chat.send(ya)  # WAHA sending it again is answered once
    async with databases.owner.connect() as connection:
        query = select(func.count()).where(ledger_entries.c.user_id == user_id)
        saved = await connection.scalar(query.select_from(ledger_entries))
    assert saved == 1
    assert saved_card and ID.nothing_open not in saved_card
    assert redelivered == []


async def test_a_question_whose_notices_cant_be_read_is_answered_and_they_stay_owed(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    fail_next = _failing(monkeypatch, "notices")
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    texts = AnnouncementTexts(id=AnnouncementText("Pemeliharaan", ANNOUNCED), en=None, ja=None)
    now = datetime.now(UTC)
    async with databases.app.begin() as connection:
        choice = DraftChoice(kind=AnnouncementKind.BIG, texts=texts, ends_at=None)
        draft = await create_draft(connection, choice, user_id, now)
        await publish(connection, draft.announcement_id, draft.updated_at, now, starts_on=None)
    async with talk(databases.app) as chat:
        fail_next(1)
        first = await chat.say(lid, "bantuan")
        second = await chat.say(lid, "bantuan")
    assert first and not any(ANNOUNCED in text for text in first)
    assert any(ANNOUNCED in text for text in second)
