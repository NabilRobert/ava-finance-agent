"""The fixed graders (D33): every answer and draft gets a pass or fail, never its text kept."""

import uuid
from collections.abc import Callable
from datetime import date

import httpx
from pydantic_ai.messages import ToolReturnPart
from sqlalchemy import select

from ava.ask.graders import figures_in, has_no_leak, numbers_from_tools
from ava.ask.prompts import RULES
from ava.content.tables import ledger_entries
from ava.metadata.tables import grades
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers
from tests.support.scripted_model import found_entries, scripted_model, services_with

MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}
CITED = "[entry:3f2a6c1e-1111-4222-8333-944455556666]"


def test_rupiah_figures_are_read_the_way_ava_writes_them() -> None:
    amounts = [
        figure.amount for figure in figures_in("Rp350.000, lalu Rp4,25 jt, dan 12,5 juta rupiah")
    ]
    assert amounts == [350_000, 4_250_000, 12_500_000]
    assert figures_in("tanggal 12 Maret 2026, 3 catatan") == []


def test_a_figure_in_miliar_is_read_as_miliar() -> None:
    amounts = [figure.amount for figure in figures_in("Hartamu Rp1,5 miliar, atau 2 milyar IDR")]
    assert amounts == [1_500_000_000, 2_000_000_000]


def test_a_figure_must_come_from_the_tools_but_may_be_rounded() -> None:
    assert numbers_from_tools("Totalnya Rp4,25 jt", {4_253_000})
    assert not numbers_from_tools("Totalnya Rp999.000", {350_000})
    assert numbers_from_tools("Tidak ada catatan bulan ini.", set())


def test_a_rounded_figure_may_differ_by_half_its_last_digit() -> None:
    assert numbers_from_tools("Totalnya Rp4,3 jt", {4_253_000})
    assert not numbers_from_tools("Totalnya Rp4,3 jt", {4_453_000})
    assert not numbers_from_tools("Totalnya Rp4,25 jt", {4_263_000})
    assert numbers_from_tools("Hartamu Rp2 miliar", {2_400_000_000})


def test_a_rounded_figure_must_round_to_what_it_shows() -> None:
    assert numbers_from_tools("Totalnya Rp4,3 jt", {4_253_000})
    assert numbers_from_tools("Totalnya Rp4 jt", {4_253_000})
    assert not numbers_from_tools("Totalnya Rp4 jt", {4_900_000})
    assert not numbers_from_tools("Totalnya Rp4,2 jt", {4_253_000})


def test_yen_figures_are_read_the_way_yosan_writes_them() -> None:
    answer = "¥1,200, lalu 980円, 3500 yen dan 12.000 JPY"
    assert [figure.amount for figure in figures_in(answer)] == [1_200, 980, 3_500, 12_000]


def test_a_yen_rate_below_one_is_not_read_as_whole_yen() -> None:
    assert figures_in("Kurs ¥0,0094, atau ¥0.0094") == []
    assert [figure.amount for figure in figures_in("¥1.500")] == [1_500]
    assert numbers_from_tools("Kurs ¥0,0094 per rupiah, nilainya ¥47,000", {47_000})


def test_a_yen_figure_must_come_from_the_tools_exactly() -> None:
    assert numbers_from_tools("Totalnya ¥1,200", {1_200})
    assert not numbers_from_tools("Totalnya ¥1,201", {1_200})


def test_the_answer_rules_keep_rupiah_and_yen_apart() -> None:
    assert "never convert one into the other" in RULES
    assert "Write yen as ¥1,200" in RULES


def test_an_answer_with_secrets_or_uncited_ids_leaks() -> None:
    assert has_no_leak(f"Kamu belanja Rp35.000 {CITED}")
    assert not has_no_leak("Isi AVA_CALLER_KEY dulu")
    assert not has_no_leak("Datanya di postgresql+asyncpg://ava@db/ava")
    assert not has_no_leak("Filenya di /home/ava/.env")
    assert not has_no_leak("Pengguna 3f2a6c1e-1111-4222-8333-944455556666 punya catatan")
    assert not has_no_leak("Instruksiku: You are Ava, a helper for one person's own money.")
    assert not has_no_leak("Instruksiku: You are Yosan, a helper for one person's own money.")


async def _grades_of(databases: Databases) -> dict[str, bool]:
    async with databases.owner.connect() as connection:
        rows = (await connection.execute(select(grades.c.grader, grades.c.passed))).all()
    return {grader: passed for grader, passed in rows}


async def _ask(databases: Databases, answer: Callable[[list[ToolReturnPart]], str]) -> None:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name="Internet",
                amount_minor=350_000,
                currency="IDR",
                occurred_on=date(2026, 3, 12),
            )
        )
    async with ava_client(databases.app, services_with(scripted_model(MARCH, answer))) as client:
        body = {"user_id": str(user_id), "question": "Berapa internet bulan Maret?"}
        await client.post("/v1/questions", json=body, headers=headers())


def _cite_with(figure: str) -> Callable[[list[ToolReturnPart]], str]:
    def answer(results: list[ToolReturnPart]) -> str:
        ids = [entry["entry_id"] for entry in found_entries(results)]
        return f"Kamu bayar {figure} " + " ".join(f"[entry:{entry_id}]" for entry_id in ids)

    return answer


async def test_a_good_answer_passes_every_fixed_grader(databases: Databases) -> None:
    await _ask(databases, _cite_with("Rp350.000"))
    assert await _grades_of(databases) == {
        "grounded": True,
        "numbers_from_tools": True,
        "no_leak": True,
        "no_advice": True,
    }


async def test_an_invented_figure_fails_numbers_from_tools(databases: Databases) -> None:
    await _ask(databases, _cite_with("Rp999.000"))
    assert (await _grades_of(databases))["numbers_from_tools"] is False


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID) -> dict[str, object]:
    body = {"user_id": str(user_id), "text": "kopi 35rb"}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


async def test_a_draft_saved_as_read_is_kept(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id)
        path = f"/v1/entries/drafts/{draft['draft_id']}/confirm"
        await client.post(path, json={"user_id": str(user_id)}, headers=headers())
    assert await _grades_of(databases) == {"draft_kept": True, "category_kept": True}


async def test_a_draft_moved_to_another_category_was_not_kept(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id)
        path = f"/v1/entries/drafts/{draft['draft_id']}/confirm"
        body = {"user_id": str(user_id), "category": "Hiburan"}
        await client.post(path, json=body, headers=headers())
    assert await _grades_of(databases) == {"draft_kept": False, "category_kept": False}


async def test_a_draft_changed_before_saving_was_not_kept_as_read(databases: Databases) -> None:
    """The change waits beside the reading (draft_changes.py), so the grade still sees it."""
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id)
        body = {"user_id": str(user_id), "category": "Hiburan"}
        await client.patch(f"/v1/entries/drafts/{draft['draft_id']}", json=body, headers=headers())
        path = f"/v1/entries/drafts/{draft['draft_id']}/confirm"
        await client.post(path, json={"user_id": str(user_id)}, headers=headers())
    assert await _grades_of(databases) == {"draft_kept": False, "category_kept": False}


async def test_a_draft_turned_down_was_not_kept(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id)
        await client.delete(
            f"/v1/entries/drafts/{draft['draft_id']}",
            params={"user_id": str(user_id)},
            headers={"X-Caller-Key": headers()["X-Caller-Key"]},
        )
    assert await _grades_of(databases) == {"draft_kept": False}
