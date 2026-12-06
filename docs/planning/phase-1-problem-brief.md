# Phase 1: Problem brief

**Project:** Ava, a document and question agent for personal and small
business finances, plus the observability pipeline that watches it.

**Status (2026-12-04):** planning, written with Arthur step by step.
Items marked *to confirm* are my reading of his answers, not yet checked with him.

## Two systems, two users

| | Ava (the thing being watched) | The pipeline (what this repo shows off) |
|---|---|---|
| User | Anyone tracking money: a person, or a small shop | The engineer who runs Ava |
| Their pain | Receipts and bills pile up in the camera roll, and nobody can find "that internet bill from March" | They can't see which requests fail, why, or what each one costs |
| Output | Answers grounded in the user's own entries and attachments | Marts, a dashboard, failure labels |

Ava replaces Project 9, the WhatsApp finance tracker. Ava covers the
tracker's scope on a larger scale, so the tracker is frozen (2026-12-06) and
stays public as a portfolio piece: [financed-the-tracker](https://github.com/NabilRobert/financed-the-tracker), whose `docs/status.md` on `main`
records what it built. Ava has its own Telegram bot and web app (D19), and the
tracker's rules are now Ava's own requirements (D38; phase 2, "The tracker's
rules"). Ava has **its own real-data gate** (Arthur, 2026-12-04). Until that
gate passes, Ava runs on synthetic users and documents only.

## What Ava does

1. **Attach.** A user attaches a photo or a document file, such as a
   PDF bill (Arthur, 2026-12-04), to an entry they logged. The file stays
   a file. It is not turned into ledger rows. "Photo" in these docs
   means any attachment.
2. **Store.** Ava stores the photo, shrunk and encrypted, with the
   document type the user taps. It is found through the entry it's
   attached to. Reading the photo's text, masking numbers on it and
   flagging mismatches come in v2 (Arthur, 2026-12-04).
3. **Answer.** The user asks a question ("what did I pay for internet
   last month, and show me the bill"). Ava finds the entries, answers,
   and returns the photos attached to the entries it used.
4. **Fit the context.** A request acts for the person or for one of
   their businesses. The context picks the system prompt.

Amounts carry a currency (IDR, USD, EUR, …) from the start.

**Document types in v1:** receipt photo, bill, transfer screenshot.
Invoices and credit notes come when the business side matters.

## What is scored for accuracy

- **Answering:** whether the data Ava pulls for an answer is the right
  data, and whether the answer sticks to it.
- **Reading** (v2): how accurate the information Ava gathers from a
  document is, once Ava reads photos.

Answering is measured two ways: an offline score on synthetic documents with
known truth, and a content-free signal from users (a thumbs up or down).
Retrieval is scored on its own, before the answer is judged.

## The engineer's morning questions (each becomes a mart)

1. Which document type or question kind fails most, and is it getting
   worse?
2. What does one answer cost, and which step eats the money?
3. How often do we retry, and do retries rescue runs?
4. How slow is p95, and did the payday or quarter-end burst break it?
5. Why do runs fail? A classifier sorts failures into a few labels.
6. Is answering accuracy holding up?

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
the business as "former member". Deleting a business is the owner's call.

**Every request to Ava gets its own request id** (Arthur, 2026-12-03), so
each one can be told apart from the others. Retries of a request stay
under the same id, and the id follows the request through logs, traces
and the warehouse.

**Photos are stored as sent in v1** (Arthur, 2026-12-04): shrunk,
encrypted under their owner's own key, shown only to that owner, never
sent to a model and never seen by the pipeline. Deletion destroys the key,
so it reaches old backups too. Masking card, account and ID numbers, each
with a stable id per owner ("account A1"), comes with photo reading in v2.
Unlike the tracker's T13 (phase 2, rule 5), Ava accepts this for real users, and
the consent notice says so plainly (Arthur, 2026-12-04).

## Where the tracker's constraints went

The tracker's session sent six constraints on 2026-12-03, when Ava was to
extend it. Since the freeze they are part of the tracker's 17 rules, which
phase 2 lists as Ava's own requirements, each met, planned or deliberately
changed ("The tracker's rules"). Their origin is the tracker's
`docs/planning/threat-model.md` on `main`.

## Scope and schedule

Arthur (2026-12-03): the full scope fits before Jan 10. A cut line is
still written in the slice plan as a fallback.

## Out of scope

- A real accounting product, or turning photos into ledger rows.
- Any real person's data before Ava's real-data gate.
- A UI beyond Ava's bot, its web app and the engineer's dashboard.

## Open questions

- Retrieval, photo reading and how real Ava is: settled in phase 5 (D5,
  D10, data sources in phase 2).
