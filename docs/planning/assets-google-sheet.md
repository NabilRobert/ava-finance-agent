# Yosan v2: editing a Google Sheet (notes, 2026-12-13)

Part of the v2 plan. It's planned on its own once Arthur sends the sheet it should
follow. It takes over the earlier "edit an Excel in our template" idea.

## Arthur's answers so far

- **Account:** **the person's own Google account.** Yosan writes into a sheet in their
  Drive.
- **What goes in:** each asset's **name**, its **worth** and the **rate** used, plus the
  general things a holding has. The layout follows the sheet Arthur will send.
- **Reading edits back:** Arthur asked whether it should. My recommendation, waiting
  for his answer, is **no in v2: Yosan writes only**. Reasons:
  - Yosan's database stays the one real copy. Everything still goes in as drafts
    confirmed with ✅.
  - A number typed in a cell would skip the rules: amounts read by the parser, the
    sensitive-number check, and the ✅ confirmation.
  - Two copies that both change drift apart and need conflict rules.
  - The sheet gets areas Yosan owns and refreshes, and the person can add their own
    tabs and columns, which Yosan never touches.
  - Later, edits could come back as drafts to confirm. That would be its own decision.

## What I found

- **OAuth scope:**
  - `drive.file` is **non-sensitive**: per-file access to files the app creates or the
    user picks, so the verification is lighter.
  - `spreadsheets` (every sheet the person has) is **sensitive** and needs extra
    verification.
  - Use `drive.file`: Yosan creates the sheet, or the person picks it with Google's
    Picker.
  - I haven't confirmed whether `drive.file` alone avoids verification entirely, so
    check before assuming it.
  - Sources: [Sheets API scopes](https://developers.google.com/workspace/sheets/api/scopes),
    [Drive API scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth),
    [sensitive scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification).
- **D49:** agreement v5 already describes "a spreadsheet in a service they connect" as
  an optional feature, off until switched on, with its own switch and a record of the
  choice. So no new agreement is needed.
- **To plan:**
  - Google's refresh token sealed with the owner's key.
  - Revoke it at Google, and delete it, on switch-off and on "delete my data".
  - When the sheet updates: after a confirmed change, and after each price fetch.
  - Google's quotas.
  - The pipeline sees counts only.

## Settled (2026-12-13)

**Yosan writes and edits; it never reads the person's edits** (Arthur: "yes writes only
and edits"). Yosan creates the sheet and keeps its own rows up to date: adding, changing
and removing them as holdings change. The person's own cells, tabs and columns are never
read and never touched. Reading edits back could come later as drafts confirmed with ✅.

## Open, from D53 (2026-12-13)

goldprice.dev's free tier reserves passing its data on for "a separate deal". Writing a
gold price into a person's sheet may count as that. Options to settle with the layout:
- write only the worked-out values;
- take metal prices from the CC0 backup (fawazahmed0) for the Sheet.

## Settled (2026-12-14), from the template

The template arrived (`Pencatatan_Aset_dan_Hutang_Rumah_Tangga.xlsx`: a summary and six
category tabs). What was settled with it:

- **Shared with Yosan, no Google sign-in.** The person makes an empty Google Sheet,
  shares it as Editor with Yosan's service account address (shown on the web with a
  copy button) and pastes its link. Yosan shows a short code to type into cell A1,
  which proves the sheet is theirs. That check, and the emptiness check, are the only
  times Yosan reads the sheet. No consent screen, no app verification, no per-person
  Google tokens: one service account key on the server.
- **The sheet must be empty.** One tab with nothing in it. Anything else is recognised
  and refused, and Yosan asks for an empty sheet; the connect screen says so first.
  Yosan then builds the template itself and fills it.
- **Two tabs,** not the template's seven:
  - **Ringkasan:** net worth, owned, owed; totals by kind with `SUMIF` over the second
    tab, so custom kinds (D61) get their own rows; the template's health indicators
    (debt-to-asset ratio, liquid share).
  - **Aset & Hutang:** one row per holding, every kind: Jenis, Nama, Dimiliki/Utang,
    Jumlah, Satuan, Nilai (Rp), Harga, Tanggal harga, Bunga (% p.a), Harga beli,
    Tanggal beli, Ditambahkan, Ditutup; a filter on the header.
  - Why: most of the category tabs' own columns are things Yosan doesn't have or won't
    keep (lots and market prices, certificate and plate numbers, tax dates), every new
    kind would need a tab, and a KPR on its property's row needs loans linked to assets.
  - Later: a third tab, Riwayat, with month-end net worth.
- **Yosan owns the two tabs.** Each update rewrites Aset & Hutang in one batch. The
  person may add their own tabs; Yosan never touches a tab it didn't make.
- **Pacing:** about 60 writes a minute is enough at today's scale. A change waits about
  30 seconds so edits in a row become one write; all writes go through one queue kept
  under the limit; the 6-hourly price refresh goes through the same queue, spread out.

## The design (2026-12-14)

Slice A6's design, settled section by section, is `assets-google-sheet-design.md`, with D62 and the sheet preview in `sheet-preview/`. It amends two points above: Yosan also reads the ✏️ columns before each write, turning sheet edits into cards to confirm, and A6 is built before A5.
