"""Ava's speed and burst bars on the local model (phase 3, D13, D15).

Runs a real Ava (`ava serve`) on a throwaway database with the real runs' synthetic people,
answering with qwen3.5:4b on the local Ollama ($0, reasoning "none") and embedding questions
with SumoPod's text-embedding-3-small, as production does (Arthur, 2026-12-04). The server
reads SUMOPOD_API_KEY from the .env in --env-dir and nothing else from it; this script never
reads the key. The embeddings cost about $0.0001, under a benchmark cap of $0.05, and the
spend is reported so it can be added to the project's $3. Three passes:

1. speed: 60 different questions, one at a time: p95 whole answer (N7, under 15 s) and
   p95 first words (under 3 s);
2. repeat: the same 60 again, so the answer cache answers (hit rate, first words);
3. burst: the 10x hour's arrival rate (1,250 an hour, N6) for --burst-minutes, with one
   model slot: how many are shed as overloaded, and the p95 of those answered.

    uv run python scripts/bench_ava.py      # needs make test-db, Ollama with qwen3.5:4b, .env

Outcomes go to data/benchmark/ava.json, which bench_summary.py turns into a table, and the
failed runs to data/benchmark/failed_runs.json, for labelling (label_studio_tasks.py).
"""

import asyncio
import base64
import json
import os
import random
import secrets
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx
import typer
from bench_database import benchmark_database, role_url
from bench_failed_runs import save_failed_runs
from bench_server import ava_server
from real_runs import BUSINESSES, INJECTED_OWNERS, PEOPLE, SEED, Outcome, ask, seed
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import create_async_engine

from ava.content.cache_tables import answer_cache
from ava.limits.budget import MICROUSD_PER_USD, spent_microusd
from ava.metadata.tables import requests
from world.ledgers import build_ledgers
from world.questions import Question, build_questions

SPEED_QUESTIONS = 60  # D15: the same 60 answering questions
BURST_PER_HOUR = 1250  # N6: 10x an average hour of about 125
SECONDS_PER_HOUR = 3600
OUTPUT = Path("data/benchmark/ava.json")
BENCHMARK_CAP_USD = "0.05"  # this database's own cap; the benchmark needs about $0.0001
BENCHMARK_QUESTION_LIMIT = 100_000  # far above the passes' few hundred questions


def server_environment(database: str, files_dir: Path) -> dict[str, str]:
    """Answers on Ollama, embeddings on SumoPod, fresh keys. The AVA_ names win over .env."""
    return {
        **os.environ,
        "AVA_APP_DATABASE_URL": role_url("ava_app", database),
        "AVA_CALLER_KEY": secrets.token_urlsafe(32),
        "AVA_MASTER_KEY": base64.b64encode(secrets.token_bytes(32)).decode(),
        "AVA_FILES_DIR": str(files_dir),
        "AVA_MODEL_BASE_URL": "http://127.0.0.1:11434/v1",
        "AVA_ANSWER_MODEL": "qwen3.5:4b",
        "AVA_EMBEDDING_MODEL": "text-embedding-3-small",
        "AVA_EMBEDDING_BASE_URL": "https://ai.sumopod.com/v1",
        # qwen3.5 thinks for about a minute at any other effort on a laptop; gpt-5-mini runs
        # at "minimal" in production (D15), so the two aren't like for like.
        "AVA_ANSWER_REASONING_EFFORT": "none",
        "AVA_MODEL_SLOTS": "1",  # one local model answers one question at a time
        # The per-person limit (D38) would refuse most of the passes' questions as rate_limited.
        "AVA_QUESTIONS_PER_WINDOW": str(BENCHMARK_QUESTION_LIMIT),
        "AVA_SPEND_CAP_USD": BENCHMARK_CAP_USD,
    }


Asked = list[tuple[Question, Outcome]]


async def one_at_a_time(client: httpx.AsyncClient, key: str, questions: list[Question]) -> Asked:
    return [(question, await ask(client, key, question)) for question in questions]


async def _ask_one(
    client: httpx.AsyncClient, key: str, question: Question
) -> tuple[Question, Outcome]:
    return question, await ask(client, key, question)


async def burst(client: httpx.AsyncClient, key: str, pool: list[Question], minutes: float) -> Asked:
    """Questions arrive at random (a Poisson process) at the burst hour's rate."""
    rate, randomness = BURST_PER_HOUR / SECONDS_PER_HOUR, random.Random(SEED)
    tasks: list[asyncio.Task[tuple[Question, Outcome]]] = []
    elapsed = 0.0
    while True:
        wait = randomness.expovariate(rate)
        elapsed += wait
        if elapsed > minutes * 60:
            break
        await asyncio.sleep(wait)
        tasks.append(asyncio.create_task(_ask_one(client, key, randomness.choice(pool))))
    return list(await asyncio.gather(*tasks))


async def _clear_cache(database: str) -> None:
    """The burst starts cold, so the cache can't make it look better than it is."""
    engine = create_async_engine(role_url("ava_app", database))
    try:
        async with engine.begin() as connection:
            await connection.execute(delete(answer_cache))
    finally:
        await engine.dispose()


async def _cache_hits(database: str, asked: Asked) -> int:
    """How many of these requests the cache answered, from Ava's own metadata."""
    ids = [outcome.request_id for _, outcome in asked if outcome.request_id]
    engine = create_async_engine(role_url("ava_app", database))
    try:
        async with engine.connect() as connection:
            hits = await connection.scalar(
                select(func.count()).where(
                    requests.c.request_id.in_(ids), requests.c.cache_hit.is_(True)
                )
            )
    finally:
        await engine.dispose()
    return hits or 0


async def _spent_usd(database: str) -> float:
    engine = create_async_engine(role_url("ava_app", database))
    try:
        async with engine.connect() as connection:
            return float(await spent_microusd(connection)) / MICROUSD_PER_USD  # sum() is a Decimal
    finally:
        await engine.dispose()


async def _passes(run: "_Run") -> dict[str, Asked]:
    database, scratch, burst_minutes = run.database, run.scratch, run.burst_minutes
    speed = run.speed_questions
    ledgers = build_ledgers(random.Random(SEED), PEOPLE, BUSINESSES, INJECTED_OWNERS)
    asked = build_questions(random.Random(SEED), ledgers, SPEED_QUESTIONS * 5)
    engine = create_async_engine(role_url("ava_app", database))
    await seed(engine, ledgers)
    await engine.dispose()
    environment = server_environment(database, scratch / "files")
    key = environment["AVA_CALLER_KEY"]
    async with ava_server(environment, run.env_dir) as base_url:
        async with httpx.AsyncClient(base_url=base_url, timeout=120.0) as client:
            first = await one_at_a_time(client, key, asked[:speed])
            repeat = await one_at_a_time(client, key, asked[:speed])
            await _clear_cache(database)
            burst_outcomes = await burst(client, key, asked[SPEED_QUESTIONS:], burst_minutes)
    return {"speed": first, "repeat": repeat, "burst": burst_outcomes}


@dataclass(frozen=True)
class _Run:
    database: str
    scratch: Path
    burst_minutes: float
    env_dir: Path  # where the server reads .env, for SUMOPOD_API_KEY
    speed_questions: int  # SPEED_QUESTIONS, or a few for a quick check of the script


async def _main(burst_minutes: float, env_dir: Path, speed_questions: int) -> dict[str, object]:
    async with benchmark_database("ava_bench_ava") as database:
        with tempfile.TemporaryDirectory() as scratch:
            passes = await _passes(
                _Run(database, Path(scratch), burst_minutes, env_dir, speed_questions)
            )
        spent = await _spent_usd(database)
        hits = {name: await _cache_hits(database, asked) for name, asked in passes.items()}
        by_request = {
            outcome.request_id: question
            for asked in passes.values()
            for question, outcome in asked
            if outcome.request_id
        }
        failed = await save_failed_runs(database, by_request)
    report: dict[str, object] = {
        "burst_minutes": burst_minutes,
        "cache_hits": hits,
        "failed_runs_saved": failed,
        "spent_usd": spent,
    }
    for name, asked in passes.items():
        report[name] = [asdict(outcome) for _, outcome in asked]
    return report


def main(
    burst_minutes: float = 10.0, env_dir: Path = Path("."), speed_questions: int = SPEED_QUESTIONS
) -> None:
    if not (env_dir / ".env").exists():
        raise typer.BadParameter(f"no .env in {env_dir}: SUMOPOD_API_KEY is needed for embeddings")
    report = asyncio.run(_main(burst_minutes, env_dir.resolve(), speed_questions))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=1))
    typer.echo(f"outcomes in {OUTPUT}; summarise with scripts/bench_summary.py")


if __name__ == "__main__":
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    typer.run(main)
