"""Made-up people asking Ava's recipe answers (D155) through /v1/questions, with a model that
only counts its calls: the recipe tests' shared helpers. Entries are placed around the
person's own today, so "this month" is theirs."""

import json
import uuid
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, tzinfo
from typing import Self

import pytest
from sqlalchemy import select

from ava.content.tables import ledger_entries
from ava.metadata.tables import request_routes
from ava.request import owners
from ava.request.owners import owner_today

from ..ava.ask.test_ask_fixed_replies import counting_model
from ..conftest import Databases
from .ava_client import add_person, ava_client, headers
from .scripted_model import services_with


@dataclass(frozen=True)
class Answered:
    text: str
    final: dict[str, object]
    model_calls: list[str]


async def today_of(databases: Databases, user_id: uuid.UUID) -> date:
    async with databases.app.connect() as connection:
        return await owner_today(connection, user_id)


async def note(databases: Databases, owner: uuid.UUID, *noted: tuple[date, str, int, str]) -> None:
    async with databases.owner.begin() as connection:
        for day, name, amount, category in noted:
            await connection.execute(
                ledger_entries.insert().values(
                    entry_id=uuid.uuid4(), user_id=owner, transaction_name=name,
                    amount_minor=amount, currency="IDR", occurred_on=day,
                    direction="spending", category=category,
                )
            )  # fmt: skip


async def person(databases: Databases) -> tuple[uuid.UUID, date]:
    """Someone with two coffees this month and one last month, and petrol last month only."""
    user_id = await add_person(databases.app)
    today = await today_of(databases, user_id)
    last_month = today.replace(day=1) - timedelta(days=1)
    await note(
        databases, user_id,
        (today, "Kopi susu", 25_000, "Makan"),
        (today, "Kopi Kenangan", 30_000, "Makan"),
        (last_month, "Kopi tubruk", 12_000, "Makan"),
        (last_month, "Bensin pertalite", 50_000, "Transport"),
    )  # fmt: skip
    return user_id, today


async def ask(
    databases: Databases, user_id: uuid.UUID, question: str, *, is_on: bool = True, **body: str
) -> Answered:
    calls: list[str] = []
    services = replace(services_with(counting_model(calls)), recipes_on=is_on)
    async with ava_client(databases.app, services) as client:
        asked = {"user_id": str(user_id), "question": question, **body}
        response = await client.post("/v1/questions", json=asked, headers=headers())
    assert response.status_code == 200, response.text
    final = json.loads(response.text.splitlines()[-1])
    return Answered(str(final.get("answer", "")), final, calls)


async def route_of(databases: Databases, answered: Answered) -> str:
    async with databases.owner.connect() as connection:
        request = uuid.UUID(str(answered.final["request_id"]))
        query = select(request_routes.c.route).where(request_routes.c.request_id == request)
        return str(await connection.scalar(query))


def pin_clock(monkeypatch: pytest.MonkeyPatch, day: date) -> None:
    """Every person's today is this day (noon in their own zone), so a test can stand on a
    weekday or a month's middle whatever the real date is."""

    class _PinnedClock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Self:
            return cls(day.year, day.month, day.day, 12, tzinfo=tz)

    monkeypatch.setattr(owners, "datetime", _PinnedClock)
