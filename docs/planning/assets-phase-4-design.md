# Yosan v2 assets: phase 4, design

**Status (2026-12-13):** settled with Arthur, piece by piece. AS numbers
point to phase 2, bars to phase 3.

The pieces:
1. Tables.
2. The price fetch.
3. Drafts.
4. Working out the total.
5. The Assets page, `/aset` and Ask.
6. Opt-in, deletion and the pipeline.

The Google Sheet is designed on its own once Arthur's file arrives.

## 1. Tables (settled 2026-12-13)

```mermaid
erDiagram
  users ||--o{ holdings : owns
  holdings ||--o{ holding_amounts : "history (AS6)"
  users ||--o{ holding_drafts : "waits for ✅"
  users ||--o{ feature_choices : "opt-in record (AS16)"
  prices }o--o{ holdings : "valued with, by unit"
```

| Table | What it holds | Who sees it |
|---|---|---|
| `holdings` | One row per thing owned or owed: `user_id`, side, kind, name, unit (a listed currency, or `XAU` or `XAG`), and optionally the purchase price, purchase currency and purchase date, and the yearly rate in basis points (−5000 to +5000), plus `closed_on`. **There's no business column until businesses get assets.** | The owner (row-level security, as `ledger_entries` in 0021) |
| `holding_amounts` | Dated amounts, never overwritten (AS6): the quantity for a priced holding (cents or milligrams), the value for a typed one. The `request_id` links to the metadata. Can be edited or deleted only to fix a mistake. | The owner |
| `holding_drafts` | Like `entry_drafts`, with `changes`, as in 0028 | The owner |
| `prices` | Shared, with no owner: unit, currency, an exact `Numeric` price per unit (per gram for metals), the time and the source. **Every fetch is kept forever**: about 50 rows a day. | Everyone: public data |
| `feature_choices` | **One shared table for every opt-in feature** (assets now; the Google Sheet and receipt reading later, per D49). Each row: `user_id`, feature, on or off, the notice's version, channel and time. The current setting is the newest row. | The owner; the admin sees on or off only (AS17) |

Net worth is never stored. It's worked out when read (piece 4).

## 2. The price fetch (settled 2026-12-13)

```mermaid
flowchart LR
  T[server cron, every 6 hours] --> J["ava fetch-prices (jobs container)"]
  J -->|main, then backup| FX[currency API: listed currencies to IDR, JPY]
  J -->|main, then backup| M[metal API: gold and silver, USD per ounce]
  FX --> C[per-gram IDR and JPY prices, exact decimals]
  M --> C
  C --> P[(prices)]
  J -. both sources fail .-> A[one admin alert per failure]
```

- **It runs from the server's cron as `ava fetch-prices`** in the existing jobs
  container, as the nightly backup and purge do. Nothing new stays running.
- Each request asks for the day's rates and sends nothing about anyone (AS9).
- **Metals:** USD per troy ounce ÷ 31.1034768 × the USD rate gives the price per
  gram, in exact decimals. Each stored price keeps both of its sources.
- **If a source fails:** Yosan tries the backup. If both fail, it keeps the last
  prices and sends one alert, never another while the failure continues (AS11).
- **The APIs themselves** are picked in phase 5, after reading their terms.

## 3. Drafts on Telegram and the web (settled 2026-12-13)

```mermaid
flowchart TD
  M["message, e.g. 'emas 10 gram'"] --> R{rules read it}
  R -->|holding words, or starts with 'aset'| D[holding draft]
  R -->|purchase-like, e.g. 'beli emas 2jt'| Q[buttons: Spending or Holding?]
  R -->|plainly spending| E[entry draft, as today]
  Q --> D
  Q --> E
  D --> N{name matches a holding?}
  N -->|none| NEW[card: new holding]
  N -->|one| UPD["card: update, old → new"]
  N -->|two or more| PICK[buttons: which one?]
  NEW --> C[✅ save · ✏️ change · 🏷️ kind · ❌ drop]
  UPD --> C
```

- Only for people who switched assets on. For everyone else, nothing changes.
- **Holding words make a holding draft:** emas, perak, gram, dolar, hutang, piutang,
  tanah, punya and similar, plus their en and ja forms.
- **A message that looks like a purchase asks Spending or Holding.**
- **A message starting with "aset" is always a holding.**
- **Purchase price, purchase date and the yearly rate are set with ✏️ on the card, or
  on the web form,** never read from the message. That keeps the parser small enough
  to meet its 90% bar.
- **The web:** an "Add" form on the Assets page (no message reading), and an edit
  drawer for a holding and its history rows (AS6).

## 4. Working out the total (settled 2026-12-13)

```mermaid
flowchart LR
  H[holdings + latest amounts on the day] --> W[worth: exact decimals]
  P[last price on or before the day] --> W
  W --> B["lines: own amount · price used, time and source · marks · value"]
  B --> S[owned, owed, net worth in the home currency]
```

- **The value of a line:**
  - A priced holding: quantity × the last price on or before the day.
  - A typed holding: its value, times the rate if it's in another currency.
  - **A yearly rate steps once a month**, compounded ((1 + r)^(1/12) a month), from
    the last typed value. The line is marked "estimate (your r%/yr)".
- **Rounding:** each line is rounded once, half up, to whole home-currency units,
  then the lines are added up. The total always equals its lines.
- **No price at all yet:** the line shows "no price yet" with no value, and the total
  says "excluding N holdings". Nothing is made up.
- **Closed holdings** drop out after `closed_on`. A negative net worth is allowed.
- **History:** the same function at each month end since the first holding was
  added, plus today.
- **One function in Yosan** serves the page, `/aset`, Ask and the Sheet, so they
  can't disagree.

## 5. The Assets page, `/aset` and Ask (settled 2026-12-13)

```mermaid
flowchart LR
  F[worth function, piece 4] --> WEB[Assets page]
  F --> TG["/aset on Telegram"]
  F --> T[Ask tool: holdings_worth]
  T --> AI[answer model, owner-locked]
```

- **Boards first:** the Assets page, the Add form, the drawer and the opt-in screen are
  drawn as boards in the redesign canvas (loading, empty, error and success states,
  in four themes), then built to them (D50).
- **The web:** a net worth card with owned and owed (the redesign's card, rolling
  digits), the breakdown by kind, the month-end history line (the app's own SVG
  chart), Add and the drawer.
- **Navigation:** its own item in the desktop sidebar, and under More on phones.
  It's shown once assets are on; before that, More offers to switch them on.
- **Telegram's `/aset`:** the total, owned and owed, and the lines by kind in the
  bot's box, split across messages when long, with a button to open the page (D30).
- **Ask:**
  - **A worked-out tool, `holdings_worth`,** returns the computed lines. The model
    quotes them and never does the sums.
  - Answers cite holdings the way they cite entries.
  - The no-advice rule is in the instructions and the grader checks it (AS23).
  - The answer cache also keys on the latest price fetch.

## 6. Opt-in, deletion and the pipeline (settled 2026-12-13)

```mermaid
flowchart TD
  OFF[assets off] -->|"/aset, or More → Assets, or Account"| N[short notice + Switch on]
  N -->|on| R[(feature_choices row: version, channel, time)]
  R --> ON[assets on: drafts, page, /aset, Ask]
  ON -->|switch off| K{keep or delete?}
  K -->|keep| HID[hidden, back when switched on]
  K -->|delete| G[3-day grace, then the owner job deletes]
```

- **Opt-in on Telegram and the web.** `/aset` and the web's More and Account pages
  show the notice and the switch. One choice counts for both, as in the first setup
  (D43).
- **The notice** is a versioned text in id, en and ja, kept like the agreement's
  texts. A new version changes only the notice.
- **Switching off with "delete" goes through rule 8's owner job:** only the owner's
  login deletes, at most two people a day, with an admin alert each time, after the
  3-day grace.
- **Making sure people understand a delete** (Arthur, 2026-12-13: "they truly
  understand what this means"). The same steps run on Telegram and the web:
  1. **The explanation**, in the person's language, with their own numbers:
     - what goes ("your 7 holdings, their history since March, purchase prices and
       yearly rates");
     - what stays ("your entries, receipts and everything else");
     - when ("deleted on 17 Dec; until then you can undo it");
     - that it can't be brought back after that, and leaves the backups within 7
       days;
     - plus a "Download a copy first" button (the export).
  2. **The warning:** a short summary, with "Keep my holdings" as the safe default
     and delete in the warning colour.
  3. **Typing a word to confirm:** HAPUS, DELETE or 削除, in their language.
  4. **After:** a message with the date and an Undo button that works until then.
  5. **A reminder the day before**, on Telegram, with Undo.
- **The deletion survives a restore (rule 9):** the deletion list gets a new line
  kind, `holdings:<user_id>`, so that `ava deletions-reapply` also deletes holdings
  a restore brought back. The restore drill tests it.
- **Gates:** G1–G5, plus the new refusals `assets_off` and `too_many_holdings`,
  recorded like the others.
- **Row-level security** covers `holdings`, `holding_amounts`, `holding_drafts` and
  `feature_choices`, with `user_id` on every row.
- **"Delete my data"** removes all of them. The export adds holdings and their
  history, with the price each value used. The restore drill checks that 0 holding
  rows are left.
- **The pipeline:**
  - New request kinds and refusal reasons, which the synthetic world makes too.
  - **Each price fetch writes one metadata row** (time, source, worked or not, how
    stale). The ingest loads it, and **a mart answers phase 3's freshness and backup
    numbers.**
  - Never a holding's name, kind or value per person.

**Phase 4 is complete.** Next: phase 5, decisions (D51 and on).
