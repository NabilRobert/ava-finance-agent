# Ava pipeline planning

Ava is a document and question agent that extends Project 9, the finance
tracker (moving to Telegram). This repo holds Ava and the observability
pipeline that watches it. The plan is written with Arthur one step at a
time.

| Doc | What it holds |
|---|---|
| [learning-plan.md](learning-plan.md) | The six-week learning plan this project anchors |
| [phase-1-problem-brief.md](phase-1-problem-brief.md) | The two users, what Ava does, the privacy rule, scope |
| [phase-2-requirements-constraints.md](phase-2-requirements-constraints.md) | Numbered requirements: identity (I), Ava (A), pipeline (P), non-functional (N) |

## Status (2026-12-03)

- **Settled:** Ava is a separate service in this repo, called by Project 9
  later; three document types; user, business and request ids, with the
  request's context picking the system prompt; multi-currency;
  metadata-only observability.
- **Settled:** phase 2, the requirements.
- **Next:** phase 3, the measurement plan.
