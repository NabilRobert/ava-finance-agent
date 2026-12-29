"""Entries questions code answers by recipe (D155), through /v1/questions: no model, own rows
only, the period always said, nothing found said in words, and the AI as today for anything
code isn't sure of, or while AVA_QUESTION_RECIPES_ON is unset. Made-up people and entries;
dates are placed around the person's own today, so "this month" is theirs."""

import json
import uuid
from dataclasses import dataclass, replace
from datetime import date, timedelta

import pytest
from sqlalchemy import select, update

from ava.content.tables import ledger_entries, users
from ava.metadata.tables import request_routes
from ava.request.owners import owner_today

from ...conftest import Databases
from ...support.announcements import freeze
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import services_with
from .test_ask_fixed_replies import counting_model


@dataclass(frozen=True)
class Answered:
    text: str
    final: dict[str, object]
    model_calls: list[str]


async def _today_of(databases: Databases, user_id: uuid.UUID) -> date:
    async with databases.app.connect() as connection:
        return await owner_today(connection, user_id)


async def _note(databases: Databases, owner: uuid.UUID, *noted: tuple[date, str, int, str]) -> None:
    async with databases.owner.begin() as connection:
        for day, name, amount, category in noted:
            await connection.execute(
                ledger_entries.insert().values(
                    entry_id=uuid.uuid4(), user_id=owner, transaction_name=name,
                    amount_minor=amount, currency="IDR", occurred_on=day,
                    direction="spending", category=category,
                )
            )  # fmt: skip


async def _person(databases: Databases) -> tuple[uuid.UUID, date]:
    """Someone with two coffees this month and one last month, and petrol last month only."""
    user_id = await add_person(databases.app)
    today = await _today_of(databases, user_id)
    last_month = today.replace(day=1) - timedelta(days=1)
    await _note(
        databases, user_id,
        (today, "Kopi susu", 25_000, "Makan"),
        (today, "Kopi Kenangan", 30_000, "Makan"),
        (last_month, "Kopi tubruk", 12_000, "Makan"),
        (last_month, "Bensin pertalite", 50_000, "Transport"),
    )  # fmt: skip
    return user_id, today


async def _ask(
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


async def _route_of(databases: Databases, answered: Answered) -> str:
    async with databases.owner.connect() as connection:
        request = uuid.UUID(str(answered.final["request_id"]))
        query = select(request_routes.c.route).where(request_routes.c.request_id == request)
        return str(await connection.scalar(query))


async def test_a_name_s_total_this_month_is_answered_by_code(databases: Databases) -> None:
    user_id, _ = await _person(databases)

    answered = await _ask(databases, user_id, "berapa kopi?")

    assert answered.model_calls == []
    assert answered.text.startswith("Bulan ini (")
    assert 'pengeluaran untuk "kopi": Rp55.000, dari 2 catatan.' in answered.text
    assert 'Kirim "semua" untuk semua tanggal.' in answered.text
    assert answered.final["is_grounded"] is True
    assert await _route_of(databases, answered) == "recipe_question"


async def test_the_recipes_are_off_unless_switched_on(databases: Databases) -> None:
    user_id, _ = await _person(databases)

    answered = await _ask(databases, user_id, "berapa kopi?", is_on=False)

    assert answered.model_calls != []


async def test_semua_asks_the_last_question_again_over_every_date(databases: Databases) -> None:
    """A bare "semua" names no language: the person's saved one answers it."""
    user_id, _ = await _person(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(language="id")
        )

    await _ask(databases, user_id, "berapa kopi?", channel="web")
    answered = await _ask(databases, user_id, "semua", channel="web")

    assert answered.model_calls == []
    assert answered.text.startswith('Selama ini, pengeluaran untuk "kopi": Rp67.000, dari 3')
    assert "Kirim" not in answered.text  # every date: nothing more to offer


async def test_nothing_this_month_but_earlier_is_said_in_words(databases: Databases) -> None:
    user_id, _ = await _person(databases)

    answered = await _ask(databases, user_id, "berapa bensin?")

    assert answered.model_calls == []
    assert 'pengeluaran untuk "bensin": belum ada yang dicatat.' in answered.text
    assert "Sebelumnya ada 1 catatan, yang terakhir" in answered.text
    assert "Rp0" not in answered.text


async def test_the_last_time_looks_at_every_date(databases: Databases) -> None:
    user_id, _ = await _person(databases)

    answered = await _ask(databases, user_id, "When did I last pay for petrol?")

    assert answered.model_calls == []
    assert answered.text.startswith("Over every date, the last spending")
    assert "Bensin pertalite" in answered.text  # "petrol" counts "bensin" (names.txt)


async def test_only_the_person_s_own_entries_are_counted(databases: Databases) -> None:
    user_id, _ = await _person(databases)
    await _person(databases)  # someone else with the same coffees

    answered = await _ask(databases, user_id, "berapa kopi selama ini")

    assert "Rp67.000, dari 3 catatan" in answered.text


@pytest.mark.parametrize(
    "question",
    [
        "berapa ikea?",  # a name none of their entries holds
        "berapa kopi selain starbucks",  # a word that changes the meaning
        "berapa pengeluaran usaha untuk kopi",  # the business, in a personal chat
        "コーヒーはいくら?",  # Japanese: code answers Indonesian and English only
    ],
)
async def test_a_question_code_isn_t_sure_of_goes_to_the_ai(
    databases: Databases, question: str
) -> None:
    user_id, _ = await _person(databases)

    answered = await _ask(databases, user_id, question)

    assert answered.model_calls != []


async def test_readings_that_find_different_entries_go_to_the_ai(databases: Databases) -> None:
    """ "makan siang": Makan's entries with "siang", or entries named "makan siang"."""
    user_id, today = await _person(databases)
    await _note(
        databases, user_id,
        (today, "Makan siang", 20_000, "Makan"),
        (today, "Nasi siang", 15_000, "Makan"),
    )  # fmt: skip

    answered = await _ask(databases, user_id, "berapa makan siang bulan ini")

    assert answered.model_calls != []


async def test_a_frozen_person_gets_no_recipe_answer(databases: Databases) -> None:
    user_id, _ = await _person(databases)
    await freeze(databases, user_id)
    services = replace(services_with(counting_model([])), recipes_on=True)

    async with ava_client(databases.app, services) as client:
        asked = {"user_id": str(user_id), "question": "berapa kopi?"}
        response = await client.post("/v1/questions", json=asked, headers=headers())

    assert json.loads(response.text.splitlines()[-1]).get("reason") == "frozen"


async def test_a_name_that_also_starts_a_longer_word_goes_to_the_ai(
    databases: Databases,
) -> None:
    """Bug 210: "tol" with a "Tolak Angin" noted may not mean only the toll road."""
    user_id, today = await _person(databases)
    await _note(
        databases, user_id,
        (today, "Tol Cipularang", 20_000, "Transport"),
        (today, "Tolak Angin", 15_000, "Kesehatan"),
    )  # fmt: skip

    answered = await _ask(databases, user_id, "berapa tol bulan ini")

    assert answered.model_calls != []


async def test_a_name_only_ever_noted_as_a_whole_word_is_answered_by_code(
    databases: Databases,
) -> None:
    user_id, today = await _person(databases)
    await _note(databases, user_id, (today, "Tol Cipularang", 20_000, "Transport"))

    answered = await _ask(databases, user_id, "berapa tol bulan ini")

    assert answered.model_calls == []
    assert 'pengeluaran untuk "tol": Rp20.000, dari 1 catatan.' in answered.text


async def test_one_entry_is_said_as_one_in_english(databases: Databases) -> None:
    user_id, today = await _person(databases)
    await _note(databases, user_id, (today, "Spotify", 55_000, "Hiburan"))

    total = await _ask(databases, user_id, "how much on spotify this month")
    times = await _ask(databases, user_id, "how many times did I pay for spotify this month")

    assert 'spending on "spotify": Rp55.000, from 1 entry.' in total.text
    assert "Counted from" in total.text and ": 1 entry." in total.text
    assert 'spending on "spotify": 1 time, Rp55.000 in all.' in times.text


async def _note_grabs_in_two_currencies(
    databases: Databases, owner: uuid.UUID, today: date
) -> None:
    await _note(
        databases, owner,
        (today, "Grab ke kantor", 40_000, "Transport"),
        (today, "Grab ke bandara", 300_000, "Transport"),
        (today, "Grab ke stasiun", 250_000, "Transport"),
    )  # fmt: skip
    async with databases.owner.begin() as connection:
        for name, yen in (("Grab Osaka", 900), ("Grab Tokyo", 1_500)):
            await connection.execute(
                ledger_entries.insert().values(
                    entry_id=uuid.uuid4(), user_id=owner, transaction_name=name,
                    amount_minor=yen, currency="JPY", occurred_on=today,
                    direction="spending", category="Transport",
                )
            )  # fmt: skip


def _amounts_in_order(text: str) -> list[str]:
    return [line.split(" | ")[2].split(" [")[0] for line in text.splitlines() if " | " in line]


async def test_the_biggest_never_ranks_two_currencies_by_the_raw_number(
    databases: Databases,
) -> None:
    """Bug 212: ¥900 came second in a top 2, above Rp250.000, by its raw number."""
    user_id, today = await _person(databases)
    await _note_grabs_in_two_currencies(databases, user_id, today)

    answered = await _ask(databases, user_id, "2 grab paling besar bulan ini")

    assert answered.model_calls == []
    assert "yang terbesar, tiap mata uang sendiri:" in answered.text
    assert _amounts_in_order(answered.text) == ["Rp300.000", "Rp250.000", "¥1,500", "¥900"]
    assert "2 terbesar tiap mata uang dari 5 catatan." in answered.text


async def test_the_one_biggest_is_each_currency_s_own(databases: Databases) -> None:
    user_id, today = await _person(databases)
    await _note_grabs_in_two_currencies(databases, user_id, today)

    answered = await _ask(databases, user_id, "what was my biggest grab this month")

    assert _amounts_in_order(answered.text) == ["Rp300.000", "¥1,500"]
    assert "the biggest in each currency of 5 entries." in answered.text
