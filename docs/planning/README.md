# Ava pipeline planning

Ava is a personal and small-business finance agent. It replaces Project 9,
the WhatsApp finance tracker, which is frozen (2026-12-06) and stays public as
a portfolio piece ([financed-the-tracker](https://github.com/NabilRobert/financed-the-tracker), `docs/status.md` on `main`); Ava takes over its
rules as its own (D38, phase 2). This repo holds Ava and the observability
pipeline that watches it. The plan is written with Arthur one step at a time.

| Doc | What it holds |
|---|---|
| [learning-plan.md](learning-plan.md) | The six-week learning plan this project anchors |
| [phase-1-problem-brief.md](phase-1-problem-brief.md) | The two users, what Ava does, the privacy rule, scope |
| [phase-2-requirements-constraints.md](phase-2-requirements-constraints.md) | Numbered requirements: identity (I), admission checks (G), Ava (A), pipeline (P), non-functional (N) |
| [phase-3-measurement-plan.md](phase-3-measurement-plan.md) | The numbers and pass bars, fixed before code; eval sets |
| [phase-4-design.md](phase-4-design.md) | The system diagram and each piece's design |
| [phase-5-decisions.md](phase-5-decisions.md) | Each decision with the options it beat |
| [slice-plan.md](slice-plan.md) | The build order, dates, checks and the cut line |
| [assets-slice-plan.md](assets-slice-plan.md) | Yosan v2's assets: the slices A1–A6, with their phases 1–4 in `assets-phase-*.md`, the decisions as D51–D58, the Google Sheet notes and the research |

## Status (2026-12-04)

- **Settled:** Ava is its own product in this repo, with its own Telegram
  bot and web app (D19), replacing the frozen tracker (D38); three document types; user, business and request ids, with the
  request's context picking the system prompt; multi-currency;
  metadata-only observability.
- **Settled:** phase 2, the requirements; phase 3, the bars; phase 4, the
  design (data model, request path, ingest, warehouse, orchestration,
  failure modes, deletion).
- **Decided so far:** ADR-001 (DuckDB now, BigQuery in January) and
  ADR-002 (Dagster).
- **Decided 2026-12-04:** v1 stores photos without reading them (photo
  reading, masking and the mismatch flag are v2); vectors in pgvector;
  bge-m3 embeddings; MCP for Ava's tools and for reading the logs.
- **Decided:** Evidence for the dashboard; Ava's own real-data gate
  (seven lines, in phase 3), which accepts encrypted, unmasked photos
  with a plain consent line; mcp-gateway in front of Ava's tools; the
  benchmark on local Ollama. Phase 5 is complete for v1.
- **Settled:** the slice plan: v1 ships by Jan 3, BigQuery Jan 4–10.
- **Next:** slice 1, data in (Dec 7–10), once the GitHub repo exists.
