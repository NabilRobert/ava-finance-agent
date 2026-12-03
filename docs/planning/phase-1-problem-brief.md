# Phase 1: Problem brief

**Project:** Ava, a document and question agent for personal and small
business finances, plus the observability pipeline that watches it.

**Status (2026-12-03):** planning, written with Arthur step by step.
Items marked *to confirm* are my reading of his answers, not yet checked with him.

## Two systems, two users

| | Ava (the thing being watched) | The pipeline (what this repo shows off) |
|---|---|---|
| User | Anyone tracking money: a person, or a small shop | The engineer who runs Ava |
| Their pain | Receipts and bills pile up in the camera roll, and nobody can find "that internet bill from March" | They can't see which requests fail, why, or what each one costs |
| Output | Answers grounded in the user's own entries and attachments | Marts, a dashboard, failure labels |

Ava extends Project 9, the finance tracker. Arthur decided on 2026-12-03
that the tracker moves from WhatsApp (WAHA) to Telegram, with the WAHA
code kept rather than deleted. That is Project 9's change, made by its
session. It is a separate
service in this repo with one contract with the tracker. The tracker
calls Ava later, after the tracker's real-data gate passes. Until then,
Ava runs on synthetic users and documents only.

## What Ava does

1. **Attach.** A user attaches a photo (receipt, bill, transfer
   screenshot) to an entry they logged. The photo stays a photo. It is
   not turned into ledger rows.
2. **Read.** Ava reads the attachment's text so it can be found and
   checked later. Ava also flags an entry whose amount doesn't match its
   attachment.
3. **Answer.** The user asks a question ("what did I pay for internet
   last month, and show me the bill"). Ava retrieves from the user's
   entries and attachment text, then answers.
4. **Fit the context.** A request acts for the person or for one of
   their businesses. The context picks the system prompt.

Amounts carry a currency (IDR, USD, EUR, …) from the start.

**Document types in v1:** receipt photo, bill, transfer screenshot.
Invoices and credit notes come when the business side matters.

## Two things are scored for accuracy

- **Reading:** how accurate the information Ava gathers from a document
  is, against known truth.
- **Answering:** whether the data Ava pulls for an answer is the right
  data, and whether the answer sticks to it.

Both are measured two ways: an offline score on synthetic documents with
known truth, and a content-free signal from users (a thumbs up or down).
Retrieval is scored on its own, before the answer is judged.

## The engineer's morning questions (each becomes a mart)

1. Which document type or question kind fails most, and is it getting
   worse?
2. What does one read or one answer cost, and which step eats the money?
3. How often do we retry, and do retries rescue runs?
4. How slow is p95, and did the payday or quarter-end burst break it?
5. Why do runs fail? A classifier sorts failures into a few labels.
6. Are reading and answering accuracy holding up?

## Privacy rule

The pipeline and the failure classifier see **metadata only**: step,
status, latency, tokens, cost, error type, check results, feedback
signals. They never see document text, amounts, merchant names or
images, **not even redacted**. Accuracy on content is measured offline
on synthetic data, where content is safe to read.

**Every entry, attachment, index chunk and run links to a user id**
(Arthur, 2026-12-03). That id is the filter that keeps one person's data
from another's, and the key that "delete my data" deletes by.

**Businesses get a business id on top** (Arthur, 2026-12-03), so the
people of one business (owner, staff, bookkeeper) share its data. A
request acts either for the person or for one business. A record is owned
by a user or by a business, never both. A membership table links users to
businesses, with two roles in v1: owner and member. The request's context,
not a fixed user type, picks the system prompt. Deleting a person removes
their personal data and memberships; business entries they made stay with
the business as "former member". Deleting a business is the owner's call. This changes
Project 9's per-person schema, so it goes through the contract review.

**Every request to Ava gets its own request id** (Arthur, 2026-12-03), so
each one can be told apart from the others. Retries of a request stay
under the same id, and the id follows the request through logs, traces
and the warehouse.

**Card, account and ID numbers** are masked on the image and in the text
before anything is stored. Each distinct number gets a stable id for its
owner ("account A1"), so two accounts stay tell-apart without the real
number being kept. Each owner's attachments are encrypted under their own
key, so deletion destroys the key and reaches old backups too. Ava
refuses a photo it can't mask confidently.

## Constraints from Project 9

Project 9's session sent these on 2026-12-03. Each one is checked in its
repo (`docs/planning/threat-model.md`, `ops/compose.yaml`).

1. **Photos are off on purpose.** WAHA's media download is disabled
   (T44), because it would decrypt every photo anyone sends, strangers'
   included, before any check runs. Turning it on for Ava is a security
   change in Project 9, with its own threat-model rows and review.
2. **No real data before the gate.** Ava's attachments and their text are
   new data. The independent review must cover them, and the consent
   notice needs a new version.
3. **No card, account or ID numbers are stored** (T13). Receipts and
   transfer screenshots carry exactly those.
4. **Deletion within 14 days.** `hapus data saya` must also delete Ava's
   photos, text and index entries, and a restore must not bring them back
   (T27).
5. **Entries are read through a role scoped to one person per call**,
   matching the tracker's row-level security.
6. **Money is whole units, never floats.** Multi-currency changes the
   tracker's schema, so it goes through the contract review.

## Scope and schedule

Arthur (2026-12-03): the full scope fits before Jan 10. A cut line is
still written in the slice plan as a fallback.

## Out of scope

- A real accounting product, or turning photos into ledger rows.
- Any real person's data before Project 9's real-data gate.
- A UI beyond the chat app (Project 9's job) and the engineer's dashboard.

## Open questions

- Retrieval: is multi-index RAG worth it, and over which indexes? Settled
  in phase 5.
- How Ava reads photos: local OCR feeding a text model, or a small vision
  model. Settled in phase 5.
- How real Ava is: a small real Ava on local Ollama for about 200 runs
  plus a generator for volume (recommended), or simulated only.
