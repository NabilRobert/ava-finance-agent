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
| `src/bot/` | Ava's Telegram bot (aiogram): a client of Ava's API, with drafts, questions, photos, invite links and deletion |
| `src/web/` | The web back end (FastAPI): Telegram login, the session cookie, CSRF, and Ava's API behind it |
| `src/ava_client/` | The one client both front ends use to call Ava's API |
| `web/` | The web app (Vue 3, TypeScript, Tailwind, Vite, Vitest): entries, the chart, ask, businesses, the admin console |
| `src/world/` | The seeded synthetic world: metadata as Ava would record it, and people with entries for Ava's real runs |
| `src/pipeline/` | The pipeline: the ingest (bookmark, lake, upsert, deletions), tracing, the BigQuery load and compare (`bigquery/`), and the `ava-pipeline` command |
| `transform/` | The dbt project: staging with the block checks, intermediate, facts, dimensions and the 8 marts; one project for DuckDB and BigQuery |
| `dashboard/` | The Evidence dashboard: one page per morning question, built from the marts |
| `migrations/`, `ops/db/`, `ops/gateway/` | Database migrations, roles, the compose stack's database, and mcp-gateway's entries for Ava |
| `ops/deploy/` | Ava, the bot and the web app on the server: compose file, Caddy block, secrets template ([runbook](docs/deploy.md)) |
| `ops/terraform/` | BigQuery's two datasets, for the sandbox (ADR-001) |
| `compose.yaml`, `Dockerfile` | The whole pipeline on a laptop |
| `tests/` | One file per part; each test name says the behaviour it pins |
| `docs/` | The guide and the plan |
| `scripts/`, `.githooks/`, `.github/` | Commit checks, the pull request link helper, the real runs and their summary, CI |

## Run it

The whole pipeline, with a sample week of synthetic data, into
`data/warehouse.duckdb`, then the dashboard on http://localhost:3000:

```bash
docker compose up
```

`scripts/fresh_clone_check.sh` proves it from a fresh clone (heavy: run it
alone). How Ava fails, and how each failure shows up, is in
[docs/failure-modes.md](docs/failure-modes.md).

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

The same marts build in BigQuery's free sandbox from synthetic data only
(`ava-pipeline bigquery load`, `build`, `compare`): see
[docs/bigquery.md](docs/bigquery.md).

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
running Ava; newcomers wait until approved in the web app's admin console
(or with `uv run ava approvals`):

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
running Ava and write [docs/real-runs.md](docs/real-runs.md):

```bash
uv run python scripts/real_runs.py
uv run python scripts/summarize_real_runs.py
```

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
