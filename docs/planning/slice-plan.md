# Slice plan

**Status (2026-12-04):** agreed with Arthur. Each slice works end to end
and ends with a check. Arthur (2026-12-04): build faster than the
learning plan's weekly pace, so v1 ships by Jan 3 and the last week of
the plan takes BigQuery, which was meant for January. The course work
in the learning plan keeps its own weeks.

| Dates | Slice | Done when |
|---|---|---|
| Dec 7–10 | **1. Data in.** Ava's metadata tables, written by Ava's own code (schema version, read-only role); the synthetic generator (about 500 users, 3,000 requests a day, the 10x hour); the ingest (bookmark, upsert, lake files, deletions, backfill) | pytest: a re-run changes 0 rows, a backfill makes 0 duplicates, deletions leave 0 rows |
| Dec 11–15 | **2. Warehouse.** DuckDB; dbt raw, staging, intermediate and the 8 marts; block, warn and freshness checks; `docker compose up`; ingest traces into agent-observability | The marts build, the checks pass, one ingest run shows as a trace |
| Dec 16–20 | **3. Ava v1.** Gates G1–G5; attach (images and PDFs, size limits, encryption); ask (SQL over entries, help index on pgvector with bge-m3, MCP tools behind mcp-gateway, streaming, citations, grounding check); deletion with the 3-day grace period; about 200 real runs on Ollama | Isolation and photo access tests at 0; the 200 runs are in the metadata tables |
| Dec 21–27 | **4. Run it for real.** Arthur labels 40–50 failed runs in Label Studio (first 10 without drafts, about 2–3 h); Dagster hourly and nightly jobs; retries; alerts to Telegram; answer cache; load shedding; the benchmark (p95, first words, the 10x hour) | An alert fired on purpose arrives; the speed and burst bars are measured; the eval set is labelled |
| Dec 28–Jan 3 | **5. Ship.** Classifier versus the rule baseline; the Evidence dashboard; README, `docs/guide.md`, the failure-modes write-up; the end-to-end deletion test; the fresh-clone test; publish (Arthur creates the repo) | Clone, one command, the dashboard appears |
| Jan 4–10 | **6. BigQuery.** The BigQuery target and Terraform (ADR-001); buffer if an earlier slice slipped | The same marts build in BigQuery's sandbox |
| Later | Ava's real-data gate (phase 3); wiring up Project 9 and Telegram; v2 photo reading | — |

## Progress

- **Slices 1 and 2:** built, pushed, CI green (2026-12-04).
- **Slice 3:** built so far: gates, attach, deletion with the grace period,
  the ask path with streaming, citations, grounding and the $3 cap, the help
  index (text-embedding-3-small via SumoPod), Ava's MCP server with signed
  owner tokens, and Ava's own loop reaching it through mcp-gateway (checked
  once end to end: a real gpt-5-mini answer, grounded, about $0.0013).
  Left: the 200 real runs.

## Cut line

If a slice slips, these go first, in this order (Arthur, 2026-12-04):

1. the chunker comparison;
2. the answer cache;
3. load shedding and the burst benchmark;
4. the help index (entries only);
5. Label Studio drafts (Arthur labels without them).

Everything the learning plan ranks above the serving benchmark stays:
the design doc, the working pipeline, the eval-measured AI layer, and
containers with tracing.

## Rules while building

- Heavy local jobs one at a time (Docker stacks, model runs, the
  benchmark); check `docker ps` first and stop containers afterwards.
- Lint with the complexity rules, types and tests before every commit;
  each slice is its own branch and PR.
- No paid model calls; everything runs on Ollama at $0 (N1).
