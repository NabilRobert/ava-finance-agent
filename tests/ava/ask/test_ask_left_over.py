""" "Sisa bulan ini" (D122, bug 144): the entries tool works out what is left, the person is
warned about any figure the tools didn't give, in the question's language, and a warned
answer is never kept. The entries are made up.

These test the model's path, so each question holds one word code doesn't read
("kira-kira", "roughly"): a plain "sisa bulan ini" is answered by code (D125)."""

import json
import uuid
from datetime import date
from typing import NotRequired, TypedDict

import pytest
from pydantic import TypeAdapter
from pydantic_ai.messages import ToolReturnPart
from sqlalchemy import func, select

from ava.ask.answer import AskServices
from ava.ask.grounding import UNGROUNDED_WARNINGS
from ava.content.cache_tables import answer_cache
from ava.content.tables import ledger_entries
from ava.entries.left_over import LeftOver
from ava.metadata.tables import requests

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import found_entries, scripted_model, services_with

MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}
SALARY, GROCERIES, RAMEN = 8_000_000, 1_500_000, 2_000
LEFT_IN_RUPIAH = SALARY - GROCERIES


class _Searched(TypedDict):
    """find_my_entries' result, as far as these tests read it."""

    left_over: NotRequired[LeftOver]


SEARCHED = TypeAdapter(_Searched)


async def _add(
    databases: Databases, user_id: uuid.UUID, name: str, amount: int, *, currency: str = "IDR"
) -> uuid.UUID:
    entry_id = uuid.uuid4()
    direction = "income" if name == "Gaji" else "spending"
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=entry_id,
                user_id=user_id,
                transaction_name=name,
                amount_minor=amount,
                currency=currency,
                occurred_on=date(2026, 3, 12),
                direction=direction,
            )
        )
    return entry_id


async def _a_month(databases: Databases) -> uuid.UUID:
    """A made-up March: a salary and groceries in rupiah, and one bowl of ramen in yen."""
    user_id = await add_person(databases.app)
    await _add(databases, user_id, "Gaji", SALARY)
    await _add(databases, user_id, "Belanja", GROCERIES)
    await _add(databases, user_id, "Ramen", RAMEN, currency="JPY")
    return user_id


async def _ask(
    databases: Databases,
    user_id: uuid.UUID,
    services: AskServices,
    question: str,
    channel: str | None = None,  # set: asked in the person's thread, so remembered
) -> list[dict[str, object]]:
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(user_id), "question": question}
        if channel is not None:
            body["channel"] = channel
        response = await client.post("/v1/questions", json=body, headers=headers())
    return [json.loads(line) for line in response.text.splitlines()]


def _left_over(results: list[ToolReturnPart]) -> LeftOver | None:
    """The search's left_over; None when it gave none."""
    return SEARCHED.validate_python(results[0].content).get("left_over")


def _shown(events: list[dict[str, object]]) -> str:
    return "".join(str(event.get("text", "")) for event in events)


async def test_the_tool_gives_what_is_left_per_currency_and_names_one_with_no_income(
    databases: Databases,
) -> None:
    user_id = await _a_month(databases)
    seen: list[LeftOver | None] = []

    def answer(results: list[ToolReturnPart]) -> str:
        seen.append(_left_over(results))
        return f"Rp{LEFT_IN_RUPIAH:,}".replace(",", ".")

    await _ask(
        databases, user_id, services_with(scripted_model(MARCH, answer)), "sisa maret kira-kira?"
    )
    assert seen == [{"left_minor_units": {"IDR": LEFT_IN_RUPIAH}, "no_income_noted": ["JPY"]}]


async def test_a_search_narrowed_by_a_name_or_a_category_gives_no_left_over(
    databases: Databases,
) -> None:
    user_id = await _a_month(databases)
    seen: list[LeftOver | None] = []

    def answer(results: list[ToolReturnPart]) -> str:
        seen.append(_left_over(results))
        return "Rp1.500.000"

    narrowed = {"belanja maret kira-kira?": "name_contains", "lainnya maret kira-kira?": "category"}
    for question, kind in narrowed.items():
        word = "Belanja" if kind == "name_contains" else "Lainnya"
        services = services_with(scripted_model({**MARCH, kind: word}, answer))
        await _ask(databases, user_id, services, question)
    assert seen == [None, None]


async def test_quoting_the_left_over_with_no_citation_shows_no_warning(
    databases: Databases,
) -> None:
    user_id = await _a_month(databases)
    quoted = scripted_model(MARCH, lambda _results: "Sisa uangmu bulan Maret Rp6.500.000.")
    events = await _ask(databases, user_id, services_with(quoted), "Sisa bulan ini kira-kira")
    assert events[-1]["is_grounded"] is True
    assert "⚠️" not in _shown(events)


async def test_a_left_over_below_zero_is_quoted_with_a_minus(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    await _add(databases, user_id, "Gaji", 1_000_000)
    await _add(databases, user_id, "Sewa", 1_500_000)
    quoted = scripted_model(MARCH, lambda _results: "Pengeluaranmu lebih besar: -Rp500.000.")
    events = await _ask(databases, user_id, services_with(quoted), "Sisa bulan ini kira-kira")
    assert events[-1]["is_grounded"] is True


def _made_up(results: list[ToolReturnPart]) -> str:
    entry_id = found_entries(results)[0]["entry_id"]
    return f"Sisa uangmu Rp42.000.000 [entry:{entry_id}]"


async def test_a_made_up_figure_citing_a_real_entry_is_warned_about_and_never_kept(
    databases: Databases,
) -> None:
    user_id = await _a_month(databases)
    services = services_with(scripted_model(MARCH, _made_up))
    events = await _ask(databases, user_id, services, "Sisa bulan ini kira-kira")
    assert events[-1]["is_grounded"] is False
    assert UNGROUNDED_WARNINGS["id"] in _shown(events)
    async with databases.owner.connect() as connection:
        assert await connection.scalar(select(requests.c.status)) == "failed"
        assert await connection.scalar(select(func.count()).select_from(answer_cache)) == 0


@pytest.mark.usefixtures("japanese_on")
async def test_the_warning_speaks_the_question_s_language_under_a_bare_figure(
    databases: Databases,
) -> None:
    user_id = await _a_month(databases)
    bare = scripted_model(MARCH, lambda _results: "Rp42.000.000")
    for question, language in (
        ("Berapa kira-kira sisa bulan ini", "id"),
        ("Roughly how much do I have left this month?", "en"),
        ("今月の残りはざっくりいくら？", "ja"),
    ):
        events = await _ask(databases, user_id, services_with(bare), question)
        assert events[-1]["language"] == language
        assert UNGROUNDED_WARNINGS[language] in _shown(events)


async def test_a_remembered_figure_quoted_in_a_follow_up_is_warned_about(
    databases: Databases,
) -> None:
    user_id = await _a_month(databases)
    first = scripted_model(MARCH, lambda _results: "Sisa uangmu Rp6.500.000.")
    await _ask(databases, user_id, services_with(first), "Sisa maret kira-kira?", "telegram")

    def from_memory(results: list[ToolReturnPart]) -> str:
        # This search found only the groceries: the earlier answer's figure isn't in it.
        entry_id = found_entries(results)[0]["entry_id"]
        return f"Masih Rp6.500.000 [entry:{entry_id}]"

    groceries = {**MARCH, "name_contains": "Belanja"}
    follow_up = services_with(scripted_model(groceries, from_memory))
    events = await _ask(databases, user_id, follow_up, "dan belanjanya?", "telegram")
    assert events[-1]["is_grounded"] is False
    assert UNGROUNDED_WARNINGS["id"] in _shown(events)
