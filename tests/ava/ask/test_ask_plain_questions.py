"""D125: a common money question code knows every word of is answered by code, with no
model and no judge, keeping its citations, entry count and route; one unknown word and the
agent answers, as before. December 2025 is used so the period is whole whatever today is."""

import json
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime

import pytest
from pydantic import TypeAdapter
from sqlalchemy import select, update

from ava.ask import plain_answer
from ava.ask.answer import AskServices
from ava.ask.judge import Judging, finish_judging
from ava.content.category_tables import custom_categories
from ava.content.tables import ledger_entries, users
from ava.metadata.tables import request_routes
from ava.metadata.vocabulary import EntryDirection

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import services_with
from .test_ask_fixed_replies import counting_model
from .test_judge import FakeJudge

CITATIONS = TypeAdapter(list[str])  # the done event's cited entry ids


@dataclass(frozen=True)
class Noted:
    name: str
    amount: int
    category: str
    direction: EntryDirection = EntryDirection.SPENDING
    currency: str = "IDR"


DECEMBER_2025 = (
    Noted("Listrik", 461_000, "Tagihan"),
    Noted("Makan siang", 46_000, "Makan"),
    Noted("Kopi susu", 31_000, "Makan"),
    Noted("Ramen", 1_200, "Makan", currency="JPY"),
    Noted("Gaji Desember", 9_000_000, "Gaji", EntryDirection.INCOME),
)


@dataclass
class Asked:
    """What one question produced: the streamed text, the done event, and what it called."""

    text: str
    done: dict[str, object]
    model_calls: list[str]
    judged: list[object]
    user_id: uuid.UUID


async def _person_with_december(databases: Databases, language: str) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(language=language)
        )
        for day, noted in enumerate(DECEMBER_2025, start=1):
            await connection.execute(
                ledger_entries.insert().values(
                    entry_id=uuid.uuid4(),
                    user_id=user_id,
                    transaction_name=noted.name,
                    amount_minor=noted.amount,
                    currency=noted.currency,
                    occurred_on=date(2025, 12, day),
                    direction=noted.direction,
                    category=noted.category,
                )
            )
    return user_id


async def _ask(
    databases: Databases,
    question: str,
    language: str = "id",
    budget_usd: float = 10.0,
    user_id: uuid.UUID | None = None,  # None: a new person with December's entries
) -> Asked:
    user_id = user_id or await _person_with_december(databases, language)
    model_calls: list[str] = []
    judge = FakeJudge(score=5)
    # D125's reader, tested alone: recipes, which answer after it, are off, so a question
    # it leaves goes to the agent.
    services: AskServices = replace(
        services_with(counting_model(model_calls), monthly_budget_usd=budget_usd),
        judging=Judging(judge, monthly_budget_usd=3.0, sample_rate=1.0),
        recipes_on=False,
    )
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(user_id), "question": question}
        response = await client.post("/v1/questions", json=body, headers=headers())
    await finish_judging()
    assert response.status_code == 200, response.text
    events = [json.loads(line) for line in response.text.splitlines()]
    text = "".join(event.get("text", "") for event in events if event["type"] == "text")
    done = next(event for event in events if event["type"] == "done")
    return Asked(text, done, model_calls, list(judge.seen), user_id)


async def _route_of(databases: Databases, request_id: object) -> str:
    async with databases.owner.connect() as connection:
        query = select(request_routes.c.route).where(
            request_routes.c.request_id == uuid.UUID(str(request_id))
        )
        return str(await connection.scalar(query))


async def test_a_plain_question_is_answered_by_code_with_no_model_and_no_judge(
    databases: Databases,
) -> None:
    asked = await _ask(databases, "pengeluaran desember 2025")

    assert asked.text.startswith(
        "Pengeluaran 1\u201331 Desember 2025: Rp538.000 dan ¥1,200, dari 4 catatan."
    )
    assert (asked.model_calls, asked.judged) == ([], [])
    assert await _route_of(databases, asked.done["request_id"]) == "plain_question"


async def test_a_plain_answer_keeps_its_citations_and_entry_count(databases: Databases) -> None:
    asked = await _ask(databases, "pengeluaran desember 2025")

    assert asked.done["is_grounded"] is True
    assert asked.done["entry_count"] == 4
    assert len(CITATIONS.validate_python(asked.done["citations"])) == 3  # the biggest three


async def test_a_plain_question_is_answered_when_the_monthly_cap_is_reached(
    databases: Databases,
) -> None:
    asked = await _ask(databases, "pemasukan desember 2025", budget_usd=0.0)

    assert asked.text.startswith("Pemasukan 1\u201331 Desember 2025: Rp9.000.000")


async def test_a_category_named_in_english_is_its_built_in_total(databases: Databases) -> None:
    asked = await _ask(databases, "how much on food in december 2025", language="en")

    assert asked.text.startswith(
        "Spending on Makan, 1\u201331 December 2025: Rp77.000 and ¥1,200, from 3 entries."
    )


async def test_an_own_category_is_answered_by_its_name(databases: Databases) -> None:
    user_id = await _person_with_december(databases, "id")
    async with databases.owner.begin() as connection:
        await connection.execute(
            custom_categories.insert().values(
                category_id=uuid.uuid4(),
                owner_kind="user",
                owner_id=user_id,
                name="Listrik Rumah",
                direction=EntryDirection.SPENDING,
                colour="#000000",
                icon="tag",
                created_at=datetime.now(UTC),
            )
        )
        await connection.execute(
            update(ledger_entries)
            .where(ledger_entries.c.transaction_name == "Listrik")
            .values(category="Listrik Rumah")
        )

    asked = await _ask(databases, "listrik rumah desember 2025", user_id=user_id)

    assert asked.text.startswith("Pengeluaran Listrik Rumah, 1\u201331 Desember 2025: Rp461.000")


async def test_the_biggest_lists_that_many_entries_with_citations(databases: Databases) -> None:
    asked = await _ask(databases, "biggest 2 incomes december 2025", language="en")

    assert asked.text.startswith("2 biggest incomes, 1\u201331 December 2025:\n- Gaji Desember |")
    assert asked.text.count("[entry:") == 1  # one income noted; real citations, bots strip them
    assert len(CITATIONS.validate_python(asked.done["citations"])) == 1


async def test_the_biggest_never_ranks_two_currencies_by_the_raw_number(
    databases: Databases,
) -> None:
    """Bug 212: the top 2 were Listrik and ¥1,200 ramen, ranked by the raw number, leaving out
    Rp46.000. Each currency's own biggest are listed, one currency after the other."""
    asked = await _ask(databases, "2 pengeluaran terbesar desember 2025")

    amounts = [
        line.split(" | ")[2].split(" [")[0] for line in asked.text.splitlines() if " | " in line
    ]
    assert asked.text.startswith("2 pengeluaran terbesar, 1\u201331 Desember 2025, tiap mata uang")
    assert amounts == ["Rp461.000", "Rp46.000", "¥1,200"]


async def test_a_month_with_nothing_noted_says_so(databases: Databases) -> None:
    asked = await _ask(databases, "pengeluaran november 2025")

    assert asked.text == "Belum ada pengeluaran yang dicatat untuk 1\u201330 November 2025."
    assert asked.model_calls == []
    assert asked.done["is_grounded"] is True  # nothing found, nothing to cite


async def test_a_question_with_one_unknown_word_goes_to_the_agent(databases: Databases) -> None:
    asked = await _ask(databases, "pengeluaran kopi desember 2025")

    assert asked.model_calls == ["called"]
    assert await _route_of(databases, asked.done["request_id"]) == "agent"


async def test_left_is_income_less_spending_from_the_search_s_own_figure(
    databases: Databases,
) -> None:
    asked = await _ask(databases, "sisa desember 2025")

    assert asked.text.startswith(
        "Sisa 1\u201331 Desember 2025: Rp8.462.000. Ini pemasukan yang dicatat (Rp9.000.000) "
        "dikurangi pengeluaran yang dicatat (Rp538.000), bukan saldo rekening."
    )
    assert "Belum ada pemasukan JPY" in asked.text  # yen spent, no yen income: no figure
    assert (asked.model_calls, asked.done["is_grounded"]) == ([], True)
    assert await _route_of(databases, asked.done["request_id"]) == "plain_question"


async def test_left_below_zero_says_short_by_and_is_still_grounded(databases: Databases) -> None:
    user_id = await _person_with_december(databases, "id")
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(ledger_entries)
            .where(ledger_entries.c.transaction_name == "Gaji Desember")
            .values(amount_minor=500_000)
        )

    asked = await _ask(databases, "sisa desember 2025", user_id=user_id)

    assert asked.text.startswith("Sisa 1\u201331 Desember 2025: kurang Rp38.000.")
    assert (asked.model_calls, asked.done["is_grounded"]) == ([], True)


async def test_a_plain_answer_s_figures_are_checked_like_the_model_s(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    def made_up(*_written_for: object) -> str:
        return "Sisa Desember 2025: Rp42.000.000."  # no search gave this figure

    monkeypatch.setattr(plain_answer, "write_answer", made_up)
    asked = await _ask(databases, "sisa desember 2025")

    assert asked.done["is_grounded"] is False
    assert asked.model_calls == []
