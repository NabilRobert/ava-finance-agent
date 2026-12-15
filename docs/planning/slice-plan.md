# Slice plan

**Status (2026-12-04):** agreed with Arthur. Each slice works end to end
and ends with a check. Arthur (2026-12-04): build faster than the
learning plan's weekly pace, so v1 ships by Jan 3 and the last week of
the plan takes BigQuery, which was meant for January. The course work
in the learning plan keeps its own weeks. Updated the same day for
D19–D22: Ava is its own product, with a Telegram bot and a web app.

| Dates | Slice | Done when |
|---|---|---|
| Done Dec 4 | **1. Data in.** Ava's metadata tables, written by Ava's own code (schema version, read-only role); the synthetic generator (about 500 users, 3,000 requests a day, the 10x hour); the ingest (bookmark, upsert, lake files, deletions, backfill) | pytest: a re-run changes 0 rows, a backfill makes 0 duplicates, deletions leave 0 rows |
| Done Dec 4 | **2. Warehouse.** DuckDB; dbt raw, staging, intermediate and the 8 marts; block, warn and freshness checks; `docker compose up`; ingest traces into agent-observability | The marts build, the checks pass, one ingest run shows as a trace |
| Dec 4–6 | **3. Ava v1.** Gates G1–G5; attach (images and PDFs, size limits, encryption, files on the VPS, D18); ask (SQL over entries, help index on pgvector, MCP tools behind mcp-gateway, streaming, citations, grounding check, the $3 cap); deletion with the 3-day grace period; about 200 real runs on gpt-5-mini (D15) | Isolation and photo access tests at 0; the 200 runs are in the metadata tables |
| Dec 7–12 | **4. The Telegram bot** (D19–D22). Ava's API learns its own people and entries: a user per Telegram account (D21), waiting for Arthur's approval (D23), with the bot messaging only Arthur when someone waits; entry drafts from a message, saved only on ✅ and correctable with ✏️ (D20), each a recorded request; the bot on aiogram 3: `/start`, write an entry, ask (the answer streams into one message), send a photo to attach it, delete my data and undo it | A scripted conversation (fake Bot API) goes start → waiting → approved → draft → ✅ → ask → cited answer → photo → deletion; an unapproved user gets nothing; approval notices reach only the admin id; isolation tests still at 0; the bot holds no model or database keys |
| Dec 13–18 | **5. The web app** (D19, D21, D22). A thin FastAPI web back end: Telegram login checked by signature and age, an HTTP-only session cookie, CSRF protection, the caller key kept server-side; Vue 3 + TypeScript + Tailwind + Vite: sign in, entries (list, filter, add by form or by message), spending by month as a chart, ask with streaming, attach, delete my data; create a business and share its invite link (D23); the admin console where Arthur approves users, businesses and members | Forged, altered or stale login data is refused; the browser never receives the caller key; Vitest and the API tests pass; one person sees the same entries on the bot and the web; only the admin id can open the console |
| Dec 19–26 | **6. Run it for real.** Arthur labels 40–50 failed runs in Label Studio (first 10 without drafts, about 2–3 h); Dagster hourly and nightly jobs; retries; alerts to Telegram; answer cache; load shedding; the benchmark (p95, first words, the 10x hour) | An alert fired on purpose arrives; the speed and burst bars are measured; the eval set is labelled |
| Dec 27–Jan 3 | **7. Ship.** Classifier versus the rule baseline; the Evidence dashboard; Ava, the bot and the web app deployed on the VPS behind HTTPS (server steps with Arthur); README, `docs/guide.md`, the failure-modes write-up; the end-to-end deletion test; the fresh-clone test | Clone, one command, the dashboard appears; the bot and the web app answer on the server |
| Jan 4–10 | **8. BigQuery.** The BigQuery target and Terraform (ADR-001); buffer if an earlier slice slipped | The same marts build in BigQuery's sandbox |
| Done Dec 6 (the first drill is Arthur's; backups moved off the bucket by D44) | **Tracker rules** (D38). The gaps in phase 2's "The tracker's rules": row-level security as a second wall; export and a retention purge (drafts, idempotency keys, expired links); an owner-only deletion job, at most two people a day, alerting each time; a deletion list kept off the server; encrypted, versioned backups with a restore drill; per-person and reply rate limits; images pinned by digest; the tracker's held-out parser corpus; an independent security review | Every row of phase 2's table reads met or changed |
| Later | Ava's real-data gate (phase 3), now for Ava's own users; WhatsApp through WAHA after assets (v2; reopens D19, 2026-12-14); reading receipt photos (v2, D10); statement import (D20) | — |

Slices 1–3 were built by Dec 4, about two weeks early; the bot and the web
app take that time, so v1 still ships by Jan 3 (Arthur, 2026-12-04: "update
the slice plan for the bot and web").

## Progress

- **Slices 1 and 2:** built, pushed, CI green (2026-12-04).
- **Slice 3:** done (2026-12-04). Gates, attach with files on the VPS (D18),
  deletion with the grace period, the ask path (streaming, citations,
  grounding, the $3 cap, minimal reasoning effort), the help index, Ava's MCP
  server behind mcp-gateway with signed owner tokens, and the real runs
  ([docs/real-runs.md](../real-runs.md)): 200 questions, 184 grounded, every
  planted injection blocked, p95 12.5 s, $0.13. The runs found six bugs, all
  fixed with tests. Real model spend for the project so far: about $0.52.
- **Slice 4:** built on `feat/telegram-bot` (stacked on `feat/ava`): users by
  Telegram account pending Arthur's approval (`ava approvals`), entry drafts
  read by the finance tracker's rupiah parser (copied, no model call),
  entries with a direction, and the aiogram bot; its scripted conversation
  passes against a fake Telegram. Left: a real run once the bot token and
  admin id are in `.env`.
- **Slice 5:** built on `feat/web-app` (stacked on `feat/telegram-bot`):
  businesses that wait for Arthur, invite links (hashed, 7 days) that the
  bot turns into join requests, the approval routes behind a second key,
  and the web's reads (entries, monthly sums, the form). The web back end
  checks Telegram's login signature and age, keeps a signed HTTP-only
  session with a CSRF token, and never sends a server key to the browser.
  The Vue app has entries with the form, the chart, ask, attach,
  businesses and the admin console. Left: a real sign-in, which needs the
  bot's domain set with @BotFather and HTTPS (slice 7).
- **Slice 6:** built early, in parallel with slice 5, on `feat/run-it-for-real`
  (stacked on `feat/telegram-bot`): Dagster's hourly and nightly jobs with
  retries and the nightly lake compaction and deletion audit; alerts to the
  admin's Telegram only (an alert fired on purpose reaches a fake Telegram in
  the tests); the answer cache (D24) and load shedding (D25); the benchmark
  scripts and the Label Studio tasks ([labelling.md](../labelling.md)). The
  10x hour's hourly run takes about 5 s, like any hour; on qwen3.5:4b the speed
  bars are missed locally (p95 24.9 s, first words 14.3 s) and met on gpt-5-mini
  for the whole answer ([benchmark.md](../benchmark.md)). Ava and the bot are
  watched through agent-observability (D26). Left: a real alert once the token
  is in `.env`; the monitoring hook-up in slice 5's files; Arthur's labelling.
- **Slice 7:** in progress on `feat/ship` (stacked on `feat/web-app`):
  - built: the Evidence dashboard in `docker compose up`; the end-to-end
    deletion test; the production compose and runbook (D27); the
    failure-modes write-up; the fresh-clone script;
  - left: the server steps with Arthur; the classifier, which needs slice
    6's labels; the lake's nightly deletion rewrite (with slice 6).

- **Slice 8:** built on `feat/bigquery` (from `main`, ahead of its dates):
  - built: one dbt project for both targets (portable macros, with DuckDB's
    marts unchanged row for row), `fct_requests` partitioned and clustered
    on BigQuery, the synthetic-only load (D29), the compare, and Terraform
    for the datasets;
  - done (2026-12-05) in Arthur's sandbox: a week of synthetic data
    loaded (about 22,000 requests and 120,000 steps), all 45 dbt nodes
    pass on BigQuery, and `compare` finds all 12 tables the same as
    DuckDB's. A one-day query on `fct_requests` reads 64 KB of its 175 KB,
    so the partitions work. Cost: $0.

- **Update (2026-12-09):** slices 4 to 8 and the tracker rules are merged and
  Yosan runs on the server behind HTTPS (D27); the real sign-in, the alerts and the
  monitoring work there. Thumbs up or down on answers (A7) came last, in the bot and
  on the web. Still open for v1:
  - Arthur's labels for the failed runs, then the classifier against the rule
    baseline (slices 6 and 7);
  - the first backup pull and restore drill (Arthur's, `docs/backups.md`);
  - the chunker comparison (first on the cut line);
  - Arthur's sign-off of the real-data gate on the deployed commit (phase 3).

- **Update (2026-12-13):** the web app was redesigned to the design boards (D50: four
  themes, FF4 the default) and reworked from feedback: legends on every chart with more
  than one series, Home's charts on a phone, Ask as the phone's middle button with
  Insights beside it, and a clearer Wawasan (it opens on its whole span, a whole year or
  month is compared with the one before, no averages, the category that changed most).
  Main at 161963d runs on the server; `feat/phone-charts-insights` comes next. None of
  it was on the slice plan, and none of it closes a v1 item. Still open for v1, three
  weeks before Jan 3, all but the last needing Arthur:
  - the real-data gate's sign-off on the deployed commit, first: phase 3 allows only
    made-up data until every line is signed (`docs/real-data-gate.md`, on
    `test/real-data-gate`, lists what proves each line and what's left to check);
  - the labels for the failed runs, then the classifier against the rule baseline.

  The chunker comparison is cut (D59, on `test/real-data-gate`): each help page is under
  500 tokens, so there was nothing to compare.

  The first backup pull and restore drill, listed as open on Dec 9, passed on Dec 7
  (`docs/backups.md`), and the Mac has pulled each night since.

- **Update (2026-12-15): v1 first, then A5; the Google Sheet waits.** After a reassessment
  against this plan, the order until Jan 3 is:
  1. the real-data gate on the deployed commit (Arthur): the timed restore drill, the
     port probe, signing consent text v6, and the green CI run for the deployed commit;
  2. Arthur's labels for the failed runs, before Dec 26;
  3. the classifier against the rule baseline (`docs/classifier-eval.md`), the last v1
     code item, once the labels are in;
  4. assets A5, the pipeline side: prices loaded by dlt, the freshness and backup mart,
     and the new request kinds in the synthetic world.

  A6 (the Google Sheet) and further polish or features wait until v1 has shipped. A6a's
  part 1 (Keterangan, #84) is merged; part 2, the sheet engine, is pushed on
  `feat/sheet-engine` and stays unmerged until after Jan 3. WhatsApp through WAHA comes
  after assets, as decided on 2026-12-14.

  A5 progress (2026-12-15): built on `feat/assets-pipeline`. The synthetic world makes
  holding drafts and confirms (with `assets_off` and `too_many_holdings`) and price
  fetches; the ingest loads `price_fetches` (migration 0038, its index);
  `mart_price_freshness` reports the 6-hour freshness share, the fetches that worked and
  the backup's share. The marts build, the deletion audit finds 0, and a test keeps
  holding names, kinds and values out of the warehouse.

## Cut line

If a slice slips, these go first, in this order, and each cut waits for
Arthur's approval first (Arthur, 2026-12-04: "still i have to approve it"):

1. the chunker comparison;
2. the answer cache;
3. load shedding and the burst benchmark;
4. the help index (entries only);
5. Label Studio drafts (Arthur labels without them);
6. the web app's chart;
7. attaching from the web (the bot already attaches).

Everything the learning plan ranks above the serving benchmark stays:
the design doc, the working pipeline, the eval-measured AI layer, and
containers with tracing.

## Rules while building

- Heavy local jobs one at a time (Docker stacks, model runs, the
  benchmark); check `docker ps` first and stop containers afterwards.
- Lint with the complexity rules, types and tests before every commit;
  each slice is its own branch and PR.
- Paid model calls only under the $3 cap enforced in Ava's code (N1, D15);
  the benchmark's local side runs on Ollama at $0.
