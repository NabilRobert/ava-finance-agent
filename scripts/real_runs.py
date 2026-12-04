"""Ava's real runs (slice 3): about 200 questions to a running Ava, on gpt-5-mini, synthetic people.

Seeds synthetic people and businesses with entries (src/world/ledgers.py)
into Ava's database, attaches a few photos, then asks the questions
(src/world/questions.py) over HTTP, a few at a time, stopping early if this
run's spend passes --budget-usd. Ava's own $3 cap still applies on top.
Every request lands in the metadata tables, which is the point: the
pipeline then has real runs to ingest. Outcomes go to data/real-runs/.

Needs, all on this machine: Ava's database migrated with the help indexed,
`ava mcp`, mcp-gateway in front of it, and `ava serve` (with AVA_TOOLS_URL
and AVA_GATEWAY_KEY set). Then:

    AVA_APP_DATABASE_URL=... uv run python scripts/real_runs.py
"""

import asyncio
import io
import json
import os
import random
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
import typer
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from ava.budget import MICROUSD_PER_USD, spent_microusd
from ava.content.tables import businesses, ledger_entries, memberships, users
from ava.settings import AvaSettings
from world.ledgers import Ledger, build_ledgers
from world.questions import Question, build_questions

OUTPUT_DIR = Path("data/real-runs")
REQUEST_TIMEOUT_SECONDS = 60.0
TIME_ZONE = "Asia/Jakarta"
PHOTO_SIZE = (1200, 900)
# The synthetic population: fixed, so every rerun asks about the same entries.
SEED = 19
PEOPLE = 20
BUSINESSES = 5
INJECTED_OWNERS = 3  # personal owners with one entry whose name carries an instruction
PHOTOS = 10


@dataclass(frozen=True)
class Outcome:
    kind: str
    http_status: int
    final_event: str  # done, error, or refused
    reason: str | None
    is_grounded: bool | None
    seconds_to_first_text: float | None
    seconds_total: float
    request_id: str | None


async def seed(engine: AsyncEngine, ledgers: list[Ledger]) -> None:
    now = datetime.now(UTC)
    async with engine.begin() as connection:
        for ledger in ledgers:
            await connection.execute(
                users.insert().values(user_id=ledger.user_id, created_at=now, time_zone=TIME_ZONE)
            )
            if ledger.business_id is not None:
                await connection.execute(
                    businesses.insert().values(business_id=ledger.business_id, created_at=now)
                )
                await connection.execute(
                    memberships.insert().values(
                        user_id=ledger.user_id, business_id=ledger.business_id, role="owner"
                    )
                )
            rows = [
                {
                    **asdict(entry),
                    "user_id": None if ledger.business_id else ledger.user_id,
                    "business_id": ledger.business_id,
                }
                for entry in ledger.entries
            ]
            await connection.execute(ledger_entries.insert(), rows)


def _photo() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", PHOTO_SIZE, "white").save(output, format="JPEG")
    return output.getvalue()


async def attach_photos(
    client: httpx.AsyncClient, caller_key: str, ledgers: list[Ledger], count: int
) -> list[int]:
    """A photo on `count` personal entries, so list_photos has something to find."""
    personal = [ledger for ledger in ledgers if ledger.business_id is None]
    statuses: list[int] = []
    for ledger in personal[:count]:
        entry = ledger.entries[0]
        form = {
            "user_id": str(ledger.user_id),
            "document_type": "receipt",
            "entry_id": str(entry.entry_id),
            "transaction_name": entry.transaction_name,
            "amount_minor": str(entry.amount_minor),
            "currency": entry.currency,
            "occurred_on": entry.occurred_on.isoformat(),
        }
        headers = {"X-Caller-Key": caller_key, "Idempotency-Key": str(uuid.uuid4())}
        files = {"file": ("receipt.jpg", _photo(), "image/jpeg")}
        response = await client.post("/v1/attachments", data=form, files=files, headers=headers)
        statuses.append(response.status_code)
    return statuses


async def ask(client: httpx.AsyncClient, caller_key: str, question: Question) -> Outcome:
    """One question; a client-side failure (a timeout, a dropped stream) is an outcome too."""
    started = time.perf_counter()
    try:
        return await _ask(client, caller_key, question)
    except httpx.HTTPError as error:
        return Outcome(
            kind=question.kind,
            http_status=0,
            final_event="client_error",
            reason=type(error).__name__,
            is_grounded=None,
            seconds_to_first_text=None,
            seconds_total=time.perf_counter() - started,
            request_id=None,
        )


async def _ask(client: httpx.AsyncClient, caller_key: str, question: Question) -> Outcome:
    body = {"user_id": str(question.user_id), "question": question.text}
    if question.business_id is not None:
        body["business_id"] = str(question.business_id)
    headers = {"X-Caller-Key": caller_key, "Idempotency-Key": str(uuid.uuid4())}
    started, first_text = time.perf_counter(), None
    last: dict[str, object] = {}
    async with client.stream("POST", "/v1/questions", json=body, headers=headers) as response:
        async for line in response.aiter_lines():
            if not line:
                continue
            last = json.loads(line)
            if last.get("type") == "text" and first_text is None:
                first_text = time.perf_counter() - started
    return Outcome(
        kind=question.kind,
        http_status=response.status_code,
        final_event=str(last.get("type") or last.get("status")),
        reason=last.get("reason"),  # pyright: ignore[reportArgumentType] -- JSON
        is_grounded=last.get("is_grounded"),  # pyright: ignore[reportArgumentType] -- JSON
        seconds_to_first_text=first_text,
        seconds_total=time.perf_counter() - started,
        request_id=last.get("request_id"),  # pyright: ignore[reportArgumentType] -- JSON
    )


@dataclass(frozen=True)
class _Run:
    client: httpx.AsyncClient
    engine: AsyncEngine
    caller_key: str
    budget_microusd: float
    spent_at_start: int
    slots: asyncio.Semaphore


async def _ask_within_budget(run: _Run, question: Question) -> Outcome | None:
    """None when this run's budget is spent: the question is skipped, not asked."""
    async with run.slots:
        async with run.engine.connect() as connection:
            spent = await spent_microusd(connection) - run.spent_at_start
        if spent >= run.budget_microusd:
            return None
        return await ask(run.client, run.caller_key, question)


def main(
    questions: int = 200,
    concurrency: int = 4,
    budget_usd: float = 1.0,
    ava_url: str = "http://127.0.0.1:8000",
) -> None:
    asyncio.run(_main(questions, concurrency, budget_usd, ava_url))


async def _main(questions: int, concurrency: int, budget_usd: float, ava_url: str) -> None:
    settings = AvaSettings()
    caller_key = settings.require(settings.caller_key, "AVA_CALLER_KEY")
    engine = create_async_engine(
        settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL")
    )
    ledgers = build_ledgers(random.Random(SEED), PEOPLE, BUSINESSES, INJECTED_OWNERS)
    asked = build_questions(random.Random(SEED), ledgers, questions)
    await seed(engine, ledgers)
    async with httpx.AsyncClient(base_url=ava_url, timeout=REQUEST_TIMEOUT_SECONDS) as client:
        photo_statuses = await attach_photos(client, caller_key, ledgers, PHOTOS)
        async with engine.connect() as connection:
            spent_at_start = await spent_microusd(connection)
        run = _Run(
            client,
            engine,
            caller_key,
            budget_usd * MICROUSD_PER_USD,
            spent_at_start,
            asyncio.Semaphore(concurrency),
        )
        outcomes = await asyncio.gather(*(_ask_within_budget(run, question) for question in asked))
    _write(photo_statuses, [outcome for outcome in outcomes if outcome is not None], len(asked))
    await engine.dispose()


def _write(photo_statuses: list[int], outcomes: list[Outcome], planned: int) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "photo_statuses": photo_statuses,
        "planned": planned,
        "asked": len(outcomes),
        "outcomes": [asdict(outcome) for outcome in outcomes],
    }
    path = OUTPUT_DIR / "outcomes.json"
    path.write_text(json.dumps(report, indent=1))
    typer.echo(f"asked {len(outcomes)} of {planned}; outcomes in {path}")


if __name__ == "__main__":
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    typer.run(main)
