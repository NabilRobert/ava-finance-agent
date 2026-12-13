# Yosan v2 assets: phase 1, problem and scope

**Status (2026-12-13):** settled with Arthur. Draft kept in the shared notes, not
the repo. Research: `assets-research.md` in this folder.

## The goal (Arthur's wording, accepted as written)

People see what they own and owe, and one net worth total in their home currency,
broken down so each number shows where it comes from. Currencies, gold and silver
are valued at the day's fetched price; everything else is typed in and confirmed
with ✅. Yosan tracks values and never says what to buy or sell.

## Who it's for

People, with personal ledgers. Every account today is a person. Business ledgers
come later.

## In scope

- **What people own:** cash, savings, e-wallets, foreign currency, gold, silver,
  property, vehicles, money owed to them, and other things.
- **What they owe:** loans, cicilan, paylater and money owed to others. It's the
  same list, marked "owed".
- **Net worth:** owned minus owed, as **one total in the home currency**. Below it,
  segments show each holding: its own amount, the rate or price used and that
  price's date, and the converted value. There's also a history over time.
- **Fetched prices:** currencies, gold and silver, once a day from a **free API**
  (the world spot price). The fetch sends nothing about anyone.
- **Typed values:** everything else, as drafts confirmed with ✅. A new value never
  rewrites the past; it's added with its date.
- **Consent:** an **opt-in switch**. Assets are off until a person switches them on
  and agrees to a short notice for this feature. The choice is recorded and can be
  switched off. Nobody else is blocked (D49's "new uses ship switched off").

## Out of scope

- Crypto and stocks, now and planned.
- Any advice on what to buy, sell or hold.
- Business equipment depreciation: **later than v2**, once a business uses Yosan.
- Shop prices scraped from Antam or Tanaka.
- Bank sync, statement import, tax filing and full double-entry accounting.
- Spreadsheets: **Yosan editing a Google Sheet**, based on a sheet Arthur will send
  (2026-12-13). It's part of the v2 plan, but planned on its own once the sheet
  arrives. It takes over the earlier "edit an Excel in our template" idea. D49's v5
  already describes "a spreadsheet in a service they connect" as an optional
  feature, off until switched on.

## What it changes

- **D39 ("no exchange rate anywhere") is amended for holdings and net worth only.**
  Entries, budgets and spending totals stay unconverted.
- D49 is applied as an opt-in feature with its own consent record.

## Next

Phase 2: the numbered requirements.
