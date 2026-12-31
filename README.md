<div align="center">

<img src="web/public/favicon-ff4.svg" alt="Yosan's logo" width="96" height="96">

# Yosan

**A money notebook you fill in by chat.**

[What it does](#what-it-does) · [How it works](#how-it-works) · [Run it](#run-it) · [Where things are](#where-things-are) · [Guide](docs/guide.md) · [Licence](#licence)

</div>

Send "kopi 25rb" (coffee, 25,000 rupiah) on Telegram, WhatsApp or the web. Yosan reads it
into a draft, you save it, and later you ask where the money went. It speaks Indonesian and
English, for one person's money or a small business's.

![Home: what is left this month, where the money went and the latest entries](docs/images/yosan-home.webp)

> [!NOTE]
> In the code, Yosan is called `ava`. The source is available for noncommercial use; see
> [Licence](#licence).

## What it does

- **Notes spending and income from a chat message,** with a photo or PDF of the receipt if
  you like. Nothing is saved until you confirm it.
- **Answers questions about your own records,** such as "pengeluaran bulan ini" (this month's
  spending), and shows entries the answer came from.
- **Tracks what you own and owe:** savings, gold, foreign currency, vehicles and loans.
- **Shows the month at a glance** on the web, and can keep a copy in your own Google Sheet.

| Home | Entries | Assets |
|---|---|---|
| ![Home on a phone](docs/images/yosan-phone-home-id.webp) | ![Entries on a phone](docs/images/yosan-phone-entries-id.webp) | ![Assets on a phone](docs/images/yosan-phone-assets-id.webp) |

Every person and amount in the pictures is made up ([all pictures](docs/images/README.md)).

## How it works

```mermaid
flowchart LR
    A[Telegram, WhatsApp or web] --> B[Yosan's API]
    B --> C[(Database)]
    C --> D[Hourly health dashboard]
```

- **Code first, AI second.** Rules read the amount, the date and most categories, and code
  answers the common questions. A model is asked only when they can't.
- **Figures are checked.** Code does the sums. If a model states a figure its tools didn't
  return, the answer carries a warning and isn't reused.
- **Each person's data stays theirs.** The tools a model may use are locked to the person
  asking. Receipts are never sent to a model.
- **The dashboard sees no content.** An hourly pipeline measures speed, failures and cost
  from request metadata only, never what people write, their files or their amounts.

![Ask: an answer with the entries it came from](docs/images/yosan-ask-cited-answer.webp)

Measured on made-up people: the [benchmark](docs/benchmark.md), 200 questions to a
[real model](docs/real-runs.md), and [how it fails](docs/failure-modes.md) and how each
failure shows up.

## Run it

### The dashboard, with sample data

Needs only Docker. It makes a week of synthetic data, then serves the dashboard on
http://localhost:3000:

```bash
docker compose up
```

### Yosan

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24 and Docker. Copy
`.env.example` to `.env` and fill it in; each setting is explained there.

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

WhatsApp also needs a WAHA server; see [the WhatsApp page](docs/guide/whatsapp.md).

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

Before changing anything, read [CONTRIBUTING.md](CONTRIBUTING.md).

## Where things are

| Path | What it holds |
|---|---|
| `src/ava/` | Yosan itself: the API and everything behind it, one package per area |
| `src/ava/api/`, `request/`, `limits/` | The HTTP API (FastAPI), what every request goes through, and the spending and rate limits |
| `src/ava/ask/` | Questions: the router, answers by code, the PydanticAI agent with owner-locked tools, grading, and the MCP server |
| `src/ava/entries/`, `parsing/` | Entries, drafts and receipts; reading money and a category out of a message |
| `src/ava/holdings/`, `sheet/` | Assets and net worth; the Google Sheet copy |
| `src/ava/signin/`, `people/`, `agreement/`, `deletion/` | Signing in, accounts and businesses, the user agreement, deleting everything |
| `src/ava/plans/`, `payments/` | Paid plans and bank transfers checked by the admin; switched off unless a start day is set |
| `src/bot/`, `src/whatsapp/`, `src/web/` | The three front ends: Telegram (aiogram), WhatsApp and the web's back end. Each is a client of the API through `src/ava_client/` |
| `web/` | The web app (Vue 3, TypeScript, Tailwind, Vite) and its browser journeys in `web/e2e/` |
| `src/pipeline/`, `transform/`, `dashboard/` | The pipeline: ingest (dlt), schedules (Dagster), dbt project and Evidence dashboard |
| `src/world/`, `src/evals/`, `evals/` | Synthetic people and data, and the offline evals (Inspect AI) |
| `migrations/`, `ops/` | Database migrations, and what running it needs |
| `tests/` | One file per part; each test's name says the behaviour it pins |
| `docs/` | The guide, the plan, the benchmark and the real runs |
| `scripts/`, `.githooks/`, `.github/` | Commit checks, benchmarks and CI |

## Learn more

- [The guide](docs/guide.md): a plain-English tour that follows real requests through the
  code, with a glossary and "where to change things".
- [The plan and its decisions](docs/planning/README.md): why it is built this way.
- [The marts in BigQuery](docs/bigquery.md): the same numbers in its free sandbox.

## Licence

Copyright (c) 2026 [Nabil Robert](https://github.com/NabilRobert).

Source available, not open source: [PolyForm Noncommercial 1.0.0](LICENSE). You may read, run
and change it for any noncommercial purpose, such as study or a hobby project. Commercial use
needs the author's permission. Versions published before this licence was added stay under MIT.
