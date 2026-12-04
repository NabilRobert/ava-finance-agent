# Phase 5: Decisions

Each decision lists the options it beat. **Settled** means Arthur chose
it, on the date given. Requirement numbers point to phase 2.

## D1: Ava is a separate service in this repo (settled 2026-12-03)

Project 9 calls Ava through one contract, after its real-data gate.

- **Beat:** building Ava inside Project 9's repo (ties this schedule to
  Project 9's security gate, and two sessions would share one repo);
  building it here and moving it later (double work).

## D2: Traces use agent-observability; the repos stay separate (settled 2026-12-03)

Ava emits spans with agent-observability's span conventions, viewed in
its Jaeger setup. Dashboard rows carry the trace id, so a failed request
opens its timeline.

- **Beat:** merging this pipeline into agent-observability, or the
  reverse. They answer different questions (one request's timeline
  versus trends over weeks), keep data for different times, and each
  repo has one owner and one story.

## D3: Failure labels in Label Studio, with agent drafts (settled 2026-12-03)

- **Reused:** Label Studio (Apache-2.0, runs in Docker), with its text
  classification template and pre-filled predictions.
- **Beat:** a custom labelling page (more to build); labels from an agent
  alone (circular: the classifier would be graded against another
  model).

## D4: The tracker moves from WAHA to Telegram (settled 2026-12-03; Project 9's change)

Arthur's decision, made in this project's chat and forwarded to Project
9's session, which owns the change and its ADR. It matters here because
Telegram bots download a photo only when asked, which makes A1 safe by
default.

## D5: Multi-index retrieval, all three indexes in v1 (settled 2026-12-03)

A router picks one or more sources per question (A5):

| Source | Tool | Why this tool |
|---|---|---|
| Entries (amounts, dates, categories) | A read-only SQL tool | Totals are sums; vector search gets sums wrong |
| Attachment text (bills, receipts) | A hybrid index: keyword plus vector | Keyword finds exact names and invoice numbers; vector finds loose phrasing |
| Help and money tips, per context | A small vector index | Different content for personal and business requests |

Every query is filtered by owner (A9), and retrieval is scored on its own
before the answer is judged (phase 3).

- **Beat:** dropping the help index for v1 (less to build, but Arthur
  wants the full set); SQL only (loses search over bill text).
- **Vectors live in pgvector** (D8); **bge-m3 makes them** (D9).

## D6 (ADR-001): DuckDB now, BigQuery added in January (settled 2026-12-03)

**Context:** the warehouse must cost $0 (N1), run offline from a fresh
clone (N2, N3), and serve the Zoomcamp capstone (cohort starts
18 January 2027). The capstone rubric scores "Cloud" 0 of 4 for work that
runs only locally, and gives its top warehouse score only to tables
"partitioned and clustered" with an explanation.

**Decision:** DuckDB is the warehouse from Week 3. In January, the same dbt
project gets a second target, BigQuery (free sandbox tier, no card), set
up with Terraform; `fct_requests` is partitioned by date and clustered by
request kind and context there.

- **Reused:** DuckDB (MIT), dbt-core and dbt-duckdb (Apache-2.0),
  dbt-bigquery (Apache-2.0), Terraform for the BigQuery setup.
- **Beat:** BigQuery only (a cloud account from day one, and a fresh clone
  can't run offline); DuckDB only (loses the Cloud and partitioning points,
  about 4–6 in all); Postgres as the warehouse (row storage, slow for
  scans over months of steps, and no new learning).
- **Cost:** $0 within the sandbox's free storage and query allowances
  (check them before January).

## D7 (ADR-002): Dagster orchestrates the pipeline (settled 2026-12-03)

**Context:** the pipeline needs a schedule, ordered steps, retries, checks
that stop bad loads, alerts, run history and backfills (P2, P5, P6), at
$0 on a laptop.

**Decision:** Dagster (Apache-2.0). It models tables as assets;
`dagster-dbt` turns each dbt model into an asset with visible lineage;
quality checks become asset checks; hourly partitions make a backfill a
range of partitions; retry policies and failure sensors feed
Alertmanager.

- **Reused:** Dagster and dagster-dbt; systems-monitoring's Alertmanager
  setup and Telegram stub for alerts.
- **Beat:** Prefect (lighter, but thinner dbt support and no asset or
  lineage view); Kestra (the Zoomcamp's tool, but YAML on the JVM and
  heavier; Arthur learns it in the cohort anyway, so Dagster adds
  breadth); cron plus GitHub Actions (no backfills, retries or lineage,
  and Actions can't reach a local database); APScheduler (a scheduler,
  not an orchestrator).
- **Cost:** heavier than Prefect (a web server and a daemon). Fine on a
  laptop; stop it when not in use.

## D8: Vectors live in pgvector, in Ava's Postgres (settled 2026-12-04)

**Decision:** the attachment and help indexes store their vectors with
pgvector (PostgreSQL licence) in the Postgres Ava already runs.

- **Why:** no new service; the owner filter, the keyword search and the
  vector search run as one query, so isolation (A9) is one `WHERE`
  clause; deleting an owner removes their vectors in the same
  transaction (A8), with no second copy to chase.
- **Size (estimate):** about 500 synthetic users with a few hundred
  chunks each is roughly 150,000 vectors, well within pgvector's range.
- **Beat:** Qdrant and Chroma (faster at millions of vectors and richer
  features, but a second copy of every owner's data for deletion to
  chase, and one more container on the laptop).
- **Cost:** $0. Revisit only if the index grows past a few million
  vectors.

## D9: bge-m3 is the embedding model (settled 2026-12-04)

**Decision:** bge-m3 (MIT), run locally in Ollama, embeds attachment
chunks, help chunks and questions.

- **Why:** strong in 100+ languages, including a receipt in one language
  and a question in another (the universal angle); handles long text;
  runs in the Ollama Ava already uses.
- **Storage (estimate):** about 150,000 vectors of 1,024 numbers, stored
  at half precision (pgvector `halfvec`), is roughly 300 MB.
- **Speed:** documents are embedded once, in the background (attach);
  a question is one short embedding, a fraction of a second.
- **Beat:** multilingual-e5-small (lighter and faster, but weaker
  search); nomic-embed-text (very fast, but mostly English).
- **Checked by:** the retrieval eval (recall at 5, phase 3). If it is
  weak, switching models is a re-index, not a redesign.
- **Cost:** $0, about 1.2 GB of disk.
