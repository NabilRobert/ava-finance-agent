# Yosan v2 assets: slice plan

**Status (2026-12-13):** agreed with Arthur. There are no dates: slices are built in
this order after Project 19's current work, and progress is reported per slice. Each
slice works end to end, ends with a phase 3 check, and stays behind the opt-in switch
(D51).

| # | Slice | Done when |
|---|---|---|
| A1 | **Data and prices.** Migrations: `holdings`, `holding_amounts`, `holding_drafts`, `prices`, `feature_choices`, with row-level security. `ava fetch-prices` with main and backup sources and the cron line (D53). The worth function (D54). | The about 50 synthetic portfolios match their hand-worked totals with 0 difference; 0 floats; a fetch with both sources down keeps the old prices, marks them stale and sends one alert; isolation stays at 0 |
| A2 | **Telegram.** The opt-in notice and switch (D51); holding drafts (D55); `/aset` with the goldprice.dev link; the five delete steps and the `holdings:` deletion-list line (D57); the export. | A scripted conversation: switch on → "emas 10 gram" → ✅ → `/aset` shows the right total and the link → switch off → type HAPUS → reminder → deleted by the owner job. The parser is at least 90% on the holdout. The restore drill leaves 0 holding rows |
| A3 | **The web.** Design boards first (D58), then the Assets page, the navigation, the Add form and the drawer for fixing history. | Built to the boards; Vitest passes; the bot and the web show the same total; p95 under 2 s with 100 holdings |
| A4 | **Ask and checks.** `holdings_worth`, holdings as citations, the answer cache keyed on prices, the no-advice rule and grader (D56), and the asset, bait and parser sets. | Asset questions at least 90% right; 0 bait questions advised; the regression gate passes |
| A5 | **The pipeline.** New request kinds and refusals in the synthetic world; the price-fetch table loaded by dlt; the freshness and backup mart. | The marts build; the deletion audit finds 0; no names or values in the warehouse |
| A6 | **The Google Sheet,** built before A5: the design is `assets-google-sheet-design.md` (D62), the preview `sheet-preview/yosan-sheet-preview.xlsx`. **A6a,** the sheet as a view: connecting on the web and by `/sheet`, both tabs, the queue. **A6b,** sheet edits as cards to confirm. | A6a: connecting scripted against a real test sheet with every refusal; the sheet's totals equal the worth with 0 difference in id, en and ja; 20 saves make 1 write, shown within 2.5 minutes, never over 50 writes a minute; unsharing sends one message; no sheet id or cell value in any span or log; the restore drill leaves 0 connections. A6b: each three-way case tested; a waiting edit survives a refresh; the database holds no cell value |

## Release

- **Switching on opens after A3**, once Telegram and the web both work.
- **Until A4 ships,** Ask says it can't see holdings yet.

## Order and parallel work

- **A1 first.** It's the base for the rest.
- **After A1:** A2, A3 (the boards can start at once) and A5 can run in parallel.
- **A4 needs A2.**
- The Project 19 session decides branches and PRs, under the repo's rules.
- **Update (2026-12-15):** v1 ships first (`slice-plan.md`, the same date), then A5.
  A6 (the Google Sheet) waits until after Jan 3: part 1 (Keterangan) is merged, and part
  2 stays unmerged on `feat/sheet-engine` until then. After A6 come A6b, the release
  decision, and WhatsApp through WAHA.

## Planning files (in docs/planning)

| Phase | File |
|---|---|
| 1 | `assets-phase-1-brief.md` |
| 2 | `assets-phase-2-requirements.md` (AS1–AS28) |
| 3 | `assets-phase-3-measurement.md` |
| 4 | `assets-phase-4-design.md` |
| 5 | `phase-5-decisions.md` (D51–D58) |
| Sheet | `assets-google-sheet.md`, `assets-google-sheet-design.md` (A6), `sheet-preview/` |
| Research | `assets-research.md` |
