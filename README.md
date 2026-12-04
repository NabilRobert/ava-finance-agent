# ava-finance-agent

Ava is a document and question agent for personal and small-business
finances. This repo holds Ava and the observability pipeline that watches
it: an hourly ingest of Ava's request metadata into a warehouse, dbt marts,
quality checks, a dashboard and a failure classifier. The pipeline sees
metadata only, never documents or amounts.

The plan is in [docs/planning](docs/planning/README.md); the code arrives
slice by slice ([slice plan](docs/planning/slice-plan.md)). A plain-English
tour of the code is in [docs/guide.md](docs/guide.md).

## Layout

| Path | What it holds |
|---|---|
| `src/ava/` | Ava: the API, gates, attach, ask (PydanticAI with owner-locked tools), deletion, encryption, its MCP server and its metadata |
| `src/bot/` | Ava's Telegram bot (aiogram): a client of Ava's API, with drafts, questions, photos and deletion |
| `src/world/` | The seeded synthetic world: metadata as Ava would record it, and people with entries for Ava's real runs |
| `src/pipeline/` | The pipeline: the ingest (bookmark, lake, upsert, deletions), the nightly lake rewrite and deletion audit, alerts, tracing, and the `ava-pipeline` command |
| `src/pipeline/orchestration/` | Dagster's hourly and nightly jobs, retries, the health check and the failed-run alert |
| `transform/` | The dbt project: staging with the block checks, intermediate, facts, dimensions and the 8 marts |
| `migrations/`, `ops/db/`, `ops/gateway/` | Database migrations, roles, the compose stack's database, and mcp-gateway's entries for Ava |
| `ops/dagster/`, `ops/label-studio/` | Dagster's instance settings, and the labelling screen for the failed runs |
| `compose.yaml`, `Dockerfile` | The whole pipeline on a laptop |
| `tests/` | One file per part; each test name says the behaviour it pins |
| `docs/` | The guide, the plan, the real runs, the benchmark and the labelling how-to |
| `scripts/`, `.githooks/`, `.github/` | Commit checks, the pull request link helper, the real runs, the benchmark (`bench_*.py`), the Label Studio tasks, CI |

## Run it

The whole pipeline, with a sample week of synthetic data, into
`data/warehouse.duckdb`:

```bash
docker compose up
```

For development:

```bash
make test-db   # a throwaway Postgres on localhost:55450
uv sync
make check     # what CI runs: commit messages, secrets, lint, types, tests
```

To fill a database and ingest it by hand, copy `.env.example` to `.env`,
create the roles (`ops/db/roles.sql`) and run `uv run alembic upgrade head`,
then:

```bash
uv run ava-pipeline generate --start 2026-12-01 --days 7 --burst 2026-12-05T12:00
uv run ava-pipeline run   # ingest, then dbt build
```

On a schedule, with retries and alerts, Dagster runs the same steps hourly (ingest,
dbt build, health check) and nightly (lake compaction, deletion audit), with its UI on
http://127.0.0.1:3000:

```bash
make dagster
```

Alerts go to one Telegram account, set by `TELEGRAM_BOT_TOKEN` and
`AVA_ADMIN_TELEGRAM_ID` in `.env`; without them they are only logged. To check
delivery, send one on purpose:

```bash
uv run ava-pipeline alert-test
```

Ava, the bot and the web back end send traces and 5-minute heartbeats to
agent-observability's viewer when `OTEL_EXPORTER_OTLP_ENDPOINT` is set; with
`AVA_TRACES_QUERY_URL` set too, Dagster's watcher alerts the admin when one goes quiet
or starts failing ([D26](docs/planning/phase-5-decisions.md)).

Traces go to [agent-observability](https://github.com/NabilRobert/agent-observability)'s
viewer when `OTEL_EXPORTER_OTLP_ENDPOINT` is set (see `compose.yaml`).

## Run Ava

With `.env` filled in (`AVA_CALLER_KEY` and `AVA_MASTER_KEY` from
`openssl rand -base64 32`, and `SUMOPOD_API_KEY`):

```bash
uv run ava index-help   # embed the help pages once (about $0.00002)
uv run ava serve        # the API on 127.0.0.1:8000
```

Its tools run in-process unless `AVA_TOOLS_URL` points at mcp-gateway's Ava
route (`ops/gateway/ava-routes.example.yaml`); then `uv run ava mcp` serves
them on 127.0.0.1:8001 behind the gateway, with `AVA_GATEWAY_KEY` set.

The Telegram bot needs `TELEGRAM_BOT_TOKEN` (from @BotFather) and
`AVA_ADMIN_TELEGRAM_ID` (the one account told about newcomers) in `.env`, and a
running Ava; newcomers wait until approved with `uv run ava approvals`:

```bash
uv run ava-bot run
```

The real runs (about 200 questions on synthetic people, about $0.30) ask a
running Ava and write [docs/real-runs.md](docs/real-runs.md):

```bash
uv run python scripts/real_runs.py
uv run python scripts/summarize_real_runs.py
```

## Benchmark

The speed and burst bars ([docs/benchmark.md](docs/benchmark.md)), at $0: the pipeline's
10x hour, then Ava answering on qwen3.5:4b in the local Ollama (embeddings from SumoPod,
a fraction of a cent), then the summary. Run one at a time; the second takes about half
an hour of the laptop:

```bash
uv run python scripts/bench_pipeline.py
uv run python scripts/bench_ava.py
uv run python scripts/bench_summary.py
```

The failed runs it keeps are Arthur's eval set; [docs/labelling.md](docs/labelling.md)
says how to label them in Label Studio.

## How changes land

- Branch from an up-to-date `origin/main`, named `<type>/<topic>`
  (`feat/ingest`, `docs/guide`); never commit to `main`.
- Commits follow [Conventional Commits](https://www.conventionalcommits.org/):
  `type(scope): subject`, lower case, imperative, at most 72 characters,
  with the Co-Authored-By footer. The commit-msg hook and CI both check it.
- `make check` passes before every commit and push (`make hooks` once per
  clone).
- A pull request opens from a prefilled link, so its title and description
  are already in place:

  ```bash
  python3 scripts/pr_url.py --branch feat/ingest --title "feat: ..." --body-file pr.md
  ```

- Pull requests merge with a merge commit; branches are kept after merging.
