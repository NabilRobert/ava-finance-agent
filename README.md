# Yosan

Yosan keeps track of personal and small-business money through chat. People write "kopi 25rb"
on Telegram, WhatsApp or the web, confirm the draft, and ask questions about their own
records. It speaks Indonesian, English and Japanese. Answers cite the entries they come
from, and code answers the common questions without a model.

This repo also holds the pipeline that watches Yosan: an hourly ingest of request metadata
into a warehouse, dbt marts, quality checks, a dashboard and a failure classifier. The
pipeline sees metadata only, never what people write, their documents or their amounts.

In the code, Yosan is called `ava`. New here? Start with the plain-English tour in
[docs/guide.md](docs/guide.md); the design and its decisions are in
[docs/planning](docs/planning/README.md).

## What it looks like

Made-up people and entries only ([all screenshots](docs/images/README.md)).

![Home: the month at a glance](docs/images/yosan-home.webp)

![Ask: an answer built from cited entries](docs/images/yosan-ask-cited-answer.webp)

## Layout

| Path | What it holds |
|---|---|
| `src/ava/` | Yosan itself: the API and everything behind it, one package per area |
| `src/ava/api/`, `request/`, `limits/` | The HTTP API (FastAPI), what every request goes through, and the spending and rate limits |
| `src/ava/ask/` | Questions: the router, answers by code, the PydanticAI agent with owner-locked tools, grading, and the MCP server |
| `src/ava/entries/`, `parsing/` | Entries, drafts and receipts; reading money and a category out of a message |
| `src/ava/holdings/`, `sheet/` | Assets and net worth; the Google Sheet copy |
| `src/ava/signin/`, `people/`, `agreement/`, `deletion/` | Signing in, accounts and businesses, the user agreement, deleting everything |
| `src/bot/`, `src/whatsapp/`, `src/web/` | The three front ends: Telegram (aiogram), WhatsApp and the web's back end. Each is a client of the API through `src/ava_client/` |
| `web/` | The web app (Vue 3, TypeScript, Tailwind, Vite) and its browser journeys in `web/e2e/` |
| `src/pipeline/`, `transform/`, `dashboard/` | The pipeline: ingest (dlt), schedules (Dagster), dbt project and Evidence dashboard |
| `src/world/`, `src/evals/`, `evals/` | Synthetic people and data, and the offline evals (Inspect AI) |
| `migrations/`, `ops/` | Database migrations, and what running it needs |
| `tests/` | One file per part; each test's name says the behaviour it pins |
| `docs/` | The guide, the plan, the benchmark and the real runs |
| `scripts/`, `.githooks/`, `.github/` | Commit checks, benchmarks and CI |

## Run the pipeline

With a sample week of synthetic data, then the dashboard on http://localhost:3000:

```bash
docker compose up
```

How it fails, and how each failure shows up, is in
[docs/failure-modes.md](docs/failure-modes.md). The same marts also build in BigQuery's free
sandbox ([docs/bigquery.md](docs/bigquery.md)).

## Run Yosan

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node and Docker. Copy `.env.example`
to `.env` and fill it in; each setting is explained there.

```bash
make test-db                  # a throwaway Postgres on localhost
uv sync
uv run alembic upgrade head   # after creating the roles in ops/db/roles.sql
uv run ava serve              # the API on 127.0.0.1:8000
```

Then the front end you want, each beside a running API:

```bash
uv run ava-bot run            # Telegram
```

```bash
cd web && npm ci && npm run build && cd .. && uv run ava-web run   # the web, on 127.0.0.1:8080
```

## Develop

```bash
make check                    # what CI runs: commit messages, secrets, lint, types, tests
make web                      # the web app's checks
cd web && npm run e2e         # the browser journeys
```

The Python tests run in parallel. For one file, run it in one process:
`uv run pytest tests/path/test_x.py`.

To fill a database with synthetic data and run the pipeline by hand:

```bash
uv run ava-pipeline generate --start 2026-12-01 --days 7 --burst 2026-12-05T12:00
uv run ava-pipeline run       # ingest, then dbt build
make dagster                  # or on a schedule, with its UI on http://127.0.0.1:3000
```

Measured, not claimed: the [benchmark](docs/benchmark.md), and about 200 questions asked of a
real Yosan for synthetic people ([docs/real-runs.md](docs/real-runs.md)).

## How changes land

- Branch from an up-to-date `origin/main`, named `<type>/<topic>`; never commit to `main`.
- Commits follow [Conventional Commits](https://www.conventionalcommits.org/):
  `type(scope): subject`, lower case, imperative, at most 72 characters, with the
  Co-Authored-By footer. The commit-msg hook (`make hooks`, once per clone) and CI check it.
- `make check` passes before every push, and pull requests merge with a merge commit.

## Licence

Copyright (c) 2026 [Nabil Robert](https://github.com/NabilRobert).

Source available, not open source: [PolyForm Noncommercial 1.0.0](LICENSE). You may read, run
and change it for any noncommercial purpose, such as study or a hobby project. Commercial use
needs the author's permission. Versions published before this licence was added stay under MIT.
