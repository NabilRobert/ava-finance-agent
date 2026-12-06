"""Deletion end to end (A8, N8; phase 4, section 7): every copy of a person goes.

One person uses Ava for real through its API (a draft, a saved entry, a
receipt, a question); another person stays. The pipeline ingests both and
builds the marts. Then the first person asks to be deleted, the grace period
passes, and the pipeline runs again. Nothing of theirs may remain: not in
Ava's content tables, its file store, its metadata, the warehouse's raw
tables, the facts, or the lake files.
"""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import duckdb
import httpx
import pytest
from sqlalchemy import func, select

from ava.agreement import CURRENT_VERSION
from ava.content.tables import attachments, entry_drafts, ledger_entries, owner_keys, users
from ava.deletion import GRACE_PERIOD, purge_due_deletions
from ava.file_store import FileStore
from ava.metadata.tables import requests
from pipeline.ingest.audit import count_leftovers
from pipeline.ingest.compaction import rewrite_lake
from pipeline.ingest.run import IngestTarget, ingest
from pipeline.ingest.warehouse import WAREHOUSE_CONFIG, open_warehouse
from pipeline.transform import build_marts
from tests.ava_client import ADMIN_KEY, CALLER_KEY, headers, jpeg
from tests.conftest import Databases
from tests.web_harness import ava_http

LEAVING, STAYING = 6001, 6002  # Telegram ids
CALLER = {"X-Caller-Key": CALLER_KEY}


async def _approved_person(ava: httpx.AsyncClient, telegram_id: int) -> str:
    person = {
        "telegram_user_id": telegram_id,
        "display_name": "Someone",
        "username": None,
        "accepted_version": CURRENT_VERSION,  # D35
    }
    user_id = str(
        (await ava.post("/v1/people/telegram", json=person, headers=CALLER)).json()["user_id"]
    )
    decision = await ava.post(
        f"/v1/admin/approvals/users/{user_id}",
        json={"approve": True},
        headers={**CALLER, "X-Admin-Key": ADMIN_KEY},
    )
    assert decision.status_code == 200
    return user_id


async def _use_ava(ava: httpx.AsyncClient, user_id: str) -> None:
    """A saved entry with a receipt, a draft left waiting, and a question."""
    draft = (
        await ava.post(
            "/v1/entries/drafts", json={"user_id": user_id, "text": "kopi 35rb"}, headers=headers()
        )
    ).json()
    entry = (
        await ava.post(
            f"/v1/entries/drafts/{draft['draft_id']}/confirm",
            json={"user_id": user_id},
            headers=headers(),
        )
    ).json()
    form = {
        "user_id": user_id,
        "document_type": "receipt",
        "entry_id": entry["entry_id"],
        "transaction_name": entry["transaction_name"],
        "amount_minor": str(entry["amount_minor"]),
        "currency": entry["currency"],
        "occurred_on": entry["occurred_on"],
    }
    attached = await ava.post(
        "/v1/attachments",
        data=form,
        files={"file": ("r.jpg", jpeg(800, 600), "image/jpeg")},
        headers=headers(),
    )
    assert attached.status_code == 200
    await ava.post(
        "/v1/entries/drafts", json={"user_id": user_id, "text": "bakso 20rb"}, headers=headers()
    )
    answer = await ava.post(
        "/v1/questions", json={"user_id": user_id, "question": "berapa kopi?"}, headers=headers()
    )
    assert answer.status_code == 200


async def _run_pipeline(databases: Databases, warehouse_path: Path, lake_dir: Path) -> None:
    warehouse = open_warehouse(warehouse_path)
    try:
        await ingest(
            IngestTarget(source=databases.pipeline, warehouse=warehouse, lake_dir=lake_dir)
        )
    finally:
        warehouse.close()  # dbt opens the file itself
    assert build_marts(warehouse_path)


async def _content_rows(databases: Databases, user_id: str) -> dict[str, int]:
    owner = uuid.UUID(user_id)
    checks = {
        "users": select(func.count()).select_from(users).where(users.c.user_id == owner),
        "entries": select(func.count())
        .select_from(ledger_entries)
        .where(ledger_entries.c.user_id == owner),
        "drafts": select(func.count())
        .select_from(entry_drafts)
        .where(entry_drafts.c.user_id == owner),
        "attachments": select(func.count())
        .select_from(attachments)
        .where(attachments.c.owner_id == owner),
        "keys": select(func.count()).select_from(owner_keys).where(owner_keys.c.owner_id == owner),
        "requests": select(func.count()).select_from(requests).where(requests.c.user_id == owner),
    }
    async with databases.owner.connect() as connection:
        return {name: await connection.scalar(query) or 0 for name, query in checks.items()}


def _warehouse_rows(warehouse_path: Path, user_id: str) -> dict[str, int]:
    with duckdb.connect(str(warehouse_path), config=WAREHOUSE_CONFIG, read_only=True) as warehouse:
        mine = "SELECT request_id FROM raw_requests WHERE user_id = ?"
        raw = warehouse.execute(
            "SELECT count(*) FROM raw_requests WHERE user_id = ?", [user_id]
        ).fetchone()
        steps = warehouse.execute(
            f"SELECT count(*) FROM raw_steps WHERE request_id IN ({mine})", [user_id]
        ).fetchone()
        total = warehouse.execute("SELECT count(*) FROM fct_requests").fetchone()
    return {
        "raw_requests": raw[0] if raw else 0,
        "raw_steps": steps[0] if steps else 0,
        "fct_requests": total[0] if total else 0,
    }


def _lake_rows(lake_dir: Path, user_id: str) -> int:
    """The person's request rows in the lake's Parquet files (steps hang off these)."""
    files = str(lake_dir / "requests" / "**" / "*.parquet")
    with duckdb.connect() as reader:
        found = reader.execute(
            "SELECT count(*) FROM read_parquet(?, hive_partitioning = false) WHERE user_id = ?",
            [files, user_id],
        ).fetchone()
    return found[0] if found else 0


@pytest.fixture
def places(tmp_path: Path) -> tuple[Path, Path, Path]:
    return tmp_path / "files", tmp_path / "warehouse.duckdb", tmp_path / "lake"


async def test_a_deleted_person_is_gone_from_ava_and_the_pipeline(
    databases: Databases, places: tuple[Path, Path, Path]
) -> None:
    files_dir, warehouse_path, lake_dir = places
    async with ava_http(databases, files_dir) as ava:
        leaving, staying = (
            await _approved_person(ava, LEAVING),
            await _approved_person(ava, STAYING),
        )
        await _use_ava(ava, leaving)
        await _use_ava(ava, staying)
        await _run_pipeline(databases, warehouse_path, lake_dir)
        before = _warehouse_rows(warehouse_path, leaving)
        asked = await ava.post(
            "/v1/deletions", json={"owner_kind": "user", "owner_id": leaving}, headers=CALLER
        )
        assert asked.status_code == 200
    files_before = len(list(files_dir.rglob("*.sealed")))
    after_grace = datetime.now(UTC) + GRACE_PERIOD + GRACE_PERIOD
    run = await purge_due_deletions(databases.owner, after_grace, FileStore(files_dir))
    assert len(run.deleted) == 1
    await _run_pipeline(databases, warehouse_path, lake_dir)

    assert before["raw_requests"] > 0 and before["raw_steps"] > 0  # the pipeline had them
    assert await _content_rows(databases, leaving) == dict.fromkeys(
        ("users", "entries", "drafts", "attachments", "keys", "requests"), 0
    )
    assert len(list(files_dir.rglob("*.sealed"))) == files_before - 1  # only theirs went
    after = _warehouse_rows(warehouse_path, leaving)
    assert (after["raw_requests"], after["raw_steps"]) == (0, 0)
    assert after["fct_requests"] == before["fct_requests"] - before["raw_requests"]
    assert (await _content_rows(databases, staying))["entries"] == 1


async def test_a_deleted_person_is_gone_from_the_lake_after_the_nightly_rewrite(
    databases: Databases, places: tuple[Path, Path, Path]
) -> None:
    files_dir, warehouse_path, lake_dir = places
    async with ava_http(databases, files_dir) as ava:
        leaving = await _approved_person(ava, LEAVING)
        await _use_ava(ava, leaving)
        await _run_pipeline(databases, warehouse_path, lake_dir)
        await ava.post(
            "/v1/deletions", json={"owner_kind": "user", "owner_id": leaving}, headers=CALLER
        )
    await purge_due_deletions(
        databases.owner, datetime.now(UTC) + GRACE_PERIOD * 2, FileStore(files_dir)
    )
    await _run_pipeline(databases, warehouse_path, lake_dir)
    assert _lake_rows(lake_dir, leaving) > 0  # the lake keeps them until the nightly run
    # Lake folders are named by the ingest's day, and the rewrite leaves today's open
    # folder alone, so the night after is when today's rows go.
    tomorrow = datetime.now(UTC).date() + timedelta(days=1)
    warehouse = open_warehouse(warehouse_path)
    try:
        rewrite_lake(warehouse, lake_dir, today=tomorrow)
        leftovers = count_leftovers(warehouse, lake_dir, today=tomorrow)
    finally:
        warehouse.close()
    assert _lake_rows(lake_dir, leaving) == 0
    assert set(leftovers.values()) == {0}
