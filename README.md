# ava-finance-agent

Yosan is a document and question agent for personal and small-business
finances. This repo holds Yosan and the observability pipeline that watches
it: an hourly ingest of Yosan's request metadata into a warehouse, dbt marts,
quality checks, a dashboard and a failure classifier. The pipeline sees
metadata only, never documents or amounts.

The plan is in [docs/planning](docs/planning/README.md); the code arrives
slice by slice ([slice plan](docs/planning/slice-plan.md)). A plain-English
tour of the code is in [docs/guide.md](docs/guide.md).

## Layout

| Path | What it holds |
|---|---|
| `src/ava/` | Yosan: the `ava` command, settings, telemetry, encryption, ids and languages at the top, plus the packages below |
| `src/ava/request/`, `limits/`, `lists/`, `database/` | What every request goes through (fields, owners, gates, recording); the spending cap, prices and rate limits; the rules a person's own lists share; the table base, engines and owner scope (row-level security) |
| `src/ava/api/` | Yosan's HTTP API: `app.py` builds it, and each other module is one area's routes |
| `src/ava/ask/` | Ask: PydanticAI with owner-locked tools, the router, the answer cache, grading, the Ask thread shared by the bot and the web, and its MCP server |
| `src/ava/entries/` | Entries: drafts, saving and changing them, categories, totals, the daily summary and receipts (attach) |
| `src/ava/holdings/` | Assets: holdings, prices and net worth (D51–D61) |
| `src/ava/signin/`, `src/ava/whatsapp/` | Sign-in (web links, email codes, passwords, web sessions, Connect Telegram); Yosan's side of WhatsApp |
| `src/ava/people/`, `src/ava/activity/`, `src/ava/deletion/` | Approvals, businesses and first setup; the admin's activity dashboard; deletion, the purge and the deletion list |
| `src/ava/agreement/`, `notices/`, `content/`, `metadata/`, `parsing/` | The user agreement; the notices shown before a feature is switched on; the content and metadata tables; reading money out of a message, and the starter word lists that place a name in a category (`parsing/category_words/`) |
| `src/ava/reports/` | Reports and ideas people send, the admin's inbox and its fixed replies (D98); off unless `REPORTS_ON` |
| `src/ava/sheet/` | The Google Sheet (D62): connecting a shared sheet, drawing its tabs, and the paced queue that keeps it current; off unless a Google key is set |
| `web/src/components/` | The Vue components: `ui/` holds the shared building blocks (fields, panels, states, switches), `brand/` the logo and mascot, and every other folder one feature's pieces |
| `src/bot/` | Yosan's Telegram bot (aiogram): a client of Yosan's API, with the agreement, drafts, holdings (`/aset`), questions, photos, invite links and deletion |
| `src/whatsapp/` | Yosan on WhatsApp behind WAHA: a signed webhook, typed words for the bot's buttons, the bot's own lines and cards, replies only, and the ban watch ([flow](docs/guide.md#the-flow-on-whatsapp-from-hubungkan-482913-to-a-saved-entry-d69-d72)) |
| `src/web/` | The web back end (FastAPI): Telegram login, the agreement, the session cookie, CSRF, and Yosan's API behind it; its routes are in `routes/`, one module per area |
| `src/ava_client/` | The one client the front ends (bot, web, WhatsApp) use to call Yosan's API |
| `web/e2e/` | The browser journeys (Playwright) through sign-in and sign-up, and the launcher that starts Ava and the web back end for them with a fake email sender ([how](docs/guide/e2e.md)) |
| `web/` | The web app (Vue 3, TypeScript, Tailwind, Vite, Vitest, vue-router, vue-i18n): one page each for Home, Entries, Add, Ask, Insights, Assets, Sheet, Businesses, Activity, Admin, Account, More, About and Terms, in Indonesian, English or Japanese; a sidebar on desktop and a bottom bar on phones |
| `src/world/` | The seeded synthetic world: metadata as Yosan would record it, and people with entries for Yosan's real runs |
| `src/evals/` | The offline suite: questions with known answers, asked of a real Yosan and graded (Inspect AI, D34); `make evals` |
| `src/pipeline/` | The pipeline: the ingest on dlt (cursor, lake, merge) and its deletions, the nightly lake rewrite and deletion audit, alerts, tracing, the BigQuery load and compare (`bigquery/`), and the `ava-pipeline` command |
| `src/pipeline/orchestration/` | Dagster's hourly and nightly jobs, retries, the health check and the failed-run alert |
| `transform/` | The dbt project: staging with the block checks, intermediate, facts, dimensions and the 9 marts; one project for DuckDB and BigQuery |
| `dashboard/` | The Evidence dashboard: one page per morning question, built from the marts |
| `migrations/`, `ops/db/`, `ops/gateway/` | Database migrations, roles, the compose stack's database, and mcp-gateway's entries for Yosan |
| `ops/dagster/`, `ops/label-studio/` | Dagster's instance settings, and the labelling screen for the failed runs |
| `ops/deploy/` | Yosan, the bot, the web app and WhatsApp on the server: compose file, Caddy block, secrets template ([runbook](docs/deploy.md)) |
| `ops/waha/` | WAHA's session settings, and WAHA on a laptop for a test phone |
| `ops/backup/` | Encrypted nightly backups on the server, the Mac's daily pull of them and the deletion list, and the restore drill ([how](docs/backups.md)) |
| `ops/terraform/` | BigQuery's two datasets, for the sandbox (ADR-001) |
| `compose.yaml`, `Dockerfile` | The whole pipeline on a laptop |
| `tests/` | One file per part; each test name says the behaviour it pins. The helpers they share (clients, fakes, factories) are in `tests/support/` |
| `docs/` | The guide, the plan, the real runs, the benchmark and the labelling how-to |
| `scripts/`, `.githooks/`, `.github/` | Commit checks, the pull request link helper, the real runs, the benchmark (`bench_*.py`), the Label Studio tasks, CI |

## What it looks like

Screenshots from synthetic data on localhost (made-up people and entries only); the full set
and how they were taken are in [docs/images/README.md](docs/images/README.md).

![Home: the month at a glance](docs/images/yosan-home.webp)

![Ask: an answer built from cited entries](docs/images/yosan-ask-cited-answer.webp)

## Run it

The whole pipeline, with a sample week of synthetic data, into
`data/warehouse.duckdb`, then the dashboard on http://localhost:3000:

```bash
docker compose up
```

`scripts/fresh_clone_check.sh` proves it from a fresh clone (heavy: run it
alone). How Yosan fails, and how each failure shows up, is in
[docs/failure-modes.md](docs/failure-modes.md).

For development:

```bash
make test-db   # a throwaway Postgres on localhost:55450
uv sync
make check     # what CI runs: commit messages, secrets, lint, types, tests
cd web && npm run e2e   # the browser journeys, Chromium only (CI adds WebKit)
```

The Python tests run in parallel, one process per CPU (pytest-xdist). For one
file, or to read a failure in order, run them in one process:
`uv run pytest tests/path/test_x.py` (no `-n`), or `make tests TEST_WORKERS=0`.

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

Yosan, the bot and the web back end send traces and 15-minute heartbeats to
agent-observability's viewer when `OTEL_EXPORTER_OTLP_ENDPOINT` is set; with
`AVA_TRACES_QUERY_URL` set too, Dagster's watcher alerts the admin when one goes quiet
or starts failing ([D26](docs/planning/phase-5-decisions.md)).

The same marts build in BigQuery's free sandbox from synthetic data only
(`ava-pipeline bigquery load`, `build`, `compare`): see
[docs/bigquery.md](docs/bigquery.md).

Traces go to [agent-observability](https://github.com/NabilRobert/agent-observability)'s
viewer when `OTEL_EXPORTER_OTLP_ENDPOINT` is set (see `compose.yaml`).

## Run Yosan

With `.env` filled in (`AVA_CALLER_KEY` and `AVA_MASTER_KEY` from
`openssl rand -base64 32`, and `SUMOPOD_API_KEY`):

```bash
uv run ava index-help   # embed the help pages once (about $0.00002)
uv run ava serve        # the API on 127.0.0.1:8000
```

Its tools run in-process unless `AVA_TOOLS_URL` points at mcp-gateway's Yosan
route (`ops/gateway/ava-routes.example.yaml`); then `uv run ava mcp` serves
them on 127.0.0.1:8001 behind the gateway, with `AVA_GATEWAY_KEY` set.

The Telegram bot needs `TELEGRAM_BOT_TOKEN` (from @BotFather) and
`AVA_ADMIN_TELEGRAM_ID` (the one account told about newcomers) in `.env`, and a
running Yosan. Newcomers are let in once they accept the agreement; with
`AVA_ADMIN_KEY` set for the bot too, the admin can Block one, approve new
businesses from Telegram, and gets a daily count (`uv run ava people block ID`
also blocks):

```bash
uv run ava-bot run
```

The web app needs, besides those, `TELEGRAM_BOT_USERNAME`, `AVA_ADMIN_KEY` and
`WEB_SESSION_SECRET` (each secret from `openssl rand -base64 32`), and the bot's
domain set with @BotFather's `/setdomain` for Telegram's login. Build the page,
then serve it and its API on 127.0.0.1:8080 (put HTTPS in front on the server):

```bash
cd web && npm ci && npm run build && cd ..
```

```bash
uv run ava-web run
```

For development, `npm run dev` in `web/` serves the page on :5173 and
forwards `/api` to the web back end; set `WEB_COOKIE_SECURE=false` for plain
http. `make web` runs the page's checks, as CI does.

The real runs (about 200 questions on synthetic people, about $0.30) ask a
running Yosan and write [docs/real-runs.md](docs/real-runs.md):

```bash
uv run python scripts/real_runs.py
uv run python scripts/summarize_real_runs.py
```

## Benchmark

The speed and burst bars ([docs/benchmark.md](docs/benchmark.md)), at $0: the pipeline's
10x hour, then Yosan answering on qwen3.5:4b in the local Ollama (embeddings from SumoPod,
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
