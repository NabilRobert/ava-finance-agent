# Liquid switches, bonds and percentages (D103)

[Back to the guide](../guide.md)

## What the person sees

On the Assets page, every holding's drawer now has a **Liquid** switch. Under it a small line
says "Follows its kind" or "Set for this holding only · Follow its kind". In Account, under
their own asset kinds, there is a new list called "Yosan's kinds" with one Liquid switch for
each of Yosan's owned kinds. There is a new kind, **Bonds** (Obligasi, 債券), which counts as
liquid unless they switch it off. And almost every amount on Assets and Home now has a
percent next to it: each kind, each holding, what is owed against what is owned, the change
in net worth, and spending and what's left as shares of income.

**Liquid** means quick to turn into cash without losing much value (D108), like cash,
savings, short deposits, money-market funds, blue-chip stocks and government bonds. The
switches in Account and the drawer say so. What is owned is split
into a liquid part and a non-liquid part. That split shows in two tiles under the net worth
card, in the "By kind" list (under a Liquid and a Non-liquid heading), and in the Google
Sheet's summary. What is owed is never liquid.

## The flow

The example: **Rina** (synthetic), home currency IDR. She owns:

| Holding | Kind | Value | Liquid before |
|---|---|---|---|
| Tabungan harian | Savings | Rp40 jt | yes (Savings is liquid by default) |
| Deposito 12 bulan | Savings | Rp20 jt | yes |
| Emas batangan | Gold | Rp10 jt | yes |
| Motor | Vehicle | Rp30 jt | no |
| KPR | Loan (owed) | Rp25 jt | never |

Owned is Rp100 jt, liquid Rp70 jt (70%), non-liquid Rp30 jt (30%). The deposit is locked
for a year, so Rina turns Liquid off for that one holding. Then she adds a bond.

### Part 1: turning Liquid off for one holding

1. **She opens the drawer.** She taps "Deposito 12 bulan". `web/src/components/assets/HoldingDrawer.vue: load`
   calls `fetchHolding` (`web/src/lib/assets.ts`), which is `GET /api/assets/holdings/{id}`.
   The web back end (`src/web/routes/assets.py: read_holding`) passes it on to Yosan's
   `GET /v1/people/{user_id}/holdings/{holding_id}` for the signed-in person. The browser
   never sends a person id: the web takes it from the session.
2. **Yosan reads the holding.** `src/ava/api/holding_edits.py: read_holding` calls `_edited`
   (people gates, then the assets switch), then `holding_detail`. That calls
   `src/ava/holdings/worth_store.py: load_holdings`, which joins each holding to the person's
   own kind (`custom_holding_kinds`) and to their answer for a fixed kind (`kind_liquidity`,
   on the same person and kind). `_kind_answer` turns that into `Holding.is_kind_liquid`, and
   the new column `holdings.is_liquid` becomes `Holding.is_liquid_chosen`. Here both are
   empty (None). The answer carries `is_liquid_chosen: null` and today's line with
   `is_liquid: true`.
3. **The switch shows.** `web/src/components/assets/HoldingLiquidChoice.vue` is shown only
   for an owned, open holding (`detail.side === 'owned' && detail.line`). The switch is on
   (from `detail.line.is_liquid`), and the note says "Follows its kind" because
   `is_liquid_chosen` is null.
4. **She flips it off.** The component emits `choose(false)`. The drawer runs
   `changeHolding(id, { is_liquid: false })` (`web/src/lib/assets.ts`), which is
   `PATCH /api/assets/holdings/{id}` with the body `{"is_liquid": false}`.
5. **The web back end passes it on.** `src/web/routes/assets.py: change_holding` needs a
   `Change` (signed in, plus the session's CSRF token, `src/web/sessions.py: checked_change`).
   The body is checked as `HoldingChangeFields` (`src/ava/holdings/fields.py`), now with an
   optional `is_liquid`. `_sent` keeps only the fields the browser sent, so a missing field
   stays as it is and a `null` clears. `_passed` sends it to Yosan's
   `PATCH /v1/people/{user_id}/holdings/{holding_id}` and `forwarded` gives Yosan's answer
   back as it came.
6. **Yosan's route.** `src/ava/api/holding_edits.py: change` wraps the edit in `_edited`
   with `use="correct"`. That matters: a Freeze (D102) stops new records but leaves
   corrections and settings open, so a frozen person can still flip the switch. Then it
   checks assets are switched on and works out the person's day.
7. **The edit.** `src/ava/holdings/edits.py: change_holding` locks the holding row
   (`locked_holding`, filtered by owner), takes the sent fields (`_set_fields`), and, if the
   holding is owed, drops `is_liquid` (what is owed keeps no answer). It runs the usual
   checks and then `UPDATE holdings SET is_liquid = false` for this one holding. Nothing else
   about the holding changes.
8. **The drawer updates.** The same transaction reads the holding again (`holding_detail`).
   Now `is_liquid_chosen` is `false` and the line's `is_liquid` is `false`. The drawer's
   `amountsChanged` stores it and emits `changed`. The switch is off and the note reads
   "Set for this holding only · Follow its kind".
9. **The page reloads its totals.** `web/src/pages/AssetsPage.vue` listens for `changed`
   and calls `load`, which fetches `GET /api/assets/worth`. Yosan's
   `src/ava/api/holdings.py: read_worth` calls `worth_store.py: worth_for`, which loads the
   holdings as above and runs `src/ava/holdings/worth.py: worth_on`.
10. **The one rule.** `worth.py: is_liquid` decides for each holding, taking the first
    answer there is:
    1. owed: never liquid;
    2. the holding's own answer (`is_liquid_chosen`);
    3. the person's answer for its kind (`is_kind_liquid`: their own kind's switch, or
       their `kind_liquidity` row for a fixed kind);
    4. Yosan's default, `LIQUID_KINDS` (cash, savings, bonds, e-wallet, foreign currency,
       gold, silver), for a fixed kind only.

    `worth_on` sums the liquid lines into `Worth.liquid`; `Worth.not_liquid` is the rest of
    `owned`. Each line in the answer has its own `is_liquid`.
11. **What Rina sees now.** Owned is still Rp100 jt. Liquid is Rp50 jt (50%), non-liquid
    Rp50 jt (50%): the two tiles in `components/assets/AssetsOverview.vue`, from
    `web/src/lib/holdingLines.ts: liquidParts`. In "By kind"
    (`components/assets/KindBreakdown.vue`), Savings is now split into **two rows**, because
    `holdingLines.ts: totalsByKind` keys each total by kind *and* liquid answer:
    - Liquid 50%: Savings Rp40 jt 40%, Gold Rp10 jt 10%
    - Non-liquid 50%: Vehicle Rp30 jt 30%, Savings Rp20 jt 20%

    That way the two headings always add up to the Liquid and Non-liquid tiles.
12. **The Google Sheet follows the next time it is drawn.** The sheet uses the same
    `worth.is_liquid`. `src/ava/sheet/render/holdings.py: _liquid_groups` writes "LIKUID" or
    "NON-LIKUID" into a hidden column Q of the Aset & Hutang tab, one per owned row. The
    Ringkasan tab's kind rows match against it (`render/summary_blocks.py`), so a split kind
    gets a row under each heading there too. `render/summary.py: _kinds_held` lists a kind
    once per answer.

### Part 2: adding a bond

13. **The Add form.** Rina picks "Bonds" from the kind picker. The owned kinds come from
    `GET /api/assets/kinds` (`fixed.owned`, which now includes `bonds`). Labels come from
    `web/src/lib/customKinds.ts: kindOptions` and `fixedKindName`. She types "ORI025",
    Rp15 jt, in IDR.
14. **The save.** `POST /api/assets/holdings` (`src/web/routes/assets.py: add_holding`) goes
    to Yosan's `POST /v1/people/{user_id}/holdings` (`src/ava/api/holding_edits.py: add`),
    then `src/ava/holdings/saves.py: add_holding`. That is a recorded request, like ✅ in
    chat. `_add_holding` checks assets are on, checks the fields (a bond is a typed value in
    a listed currency, `src/ava/holdings/asset_units.py: unit_fits`, never in grams), checks
    the first amount is today's, and inserts the holding and its first amount. The database
    accepts `bonds` because migration 0065 added it to the kinds' CHECK.
15. **Liquid by default.** The new holding has no answer of its own and Rina has no
    `kind_liquidity` row for bonds, so `is_liquid` falls through to `LIQUID_KINDS`, which now
    holds `BONDS`.
16. **The new figures.** Owned Rp115 jt, owed Rp25 jt, net Rp90 jt. Liquid Rp65 jt, non-liquid
    Rp50 jt. The percents come from `web/src/lib/shares.ts: sharePercents`:
    - Liquid **57%**, Non-liquid **43%** (56.5 and 43.5 rounded so they make 100).
    - Under Liquid: Savings 35%, Bonds 13%, Gold 9% (they make the heading's 57).
    - Under Non-liquid: Vehicle 26%, Savings 17% (they make 43).
    - The net worth card: owed is "22% of what you own" (`shares.ts: ratioPercent`, 25 of 115).
    - Each holding row in "Dimiliki" shows its share of what is owned; the KPR row in
      "Utang" shows 100% of what is owed (`holdingLines.ts: holdingShares`).

### The percentages, in one place

All the "part of a whole" percents come from `web/src/lib/shares.ts: sharePercents`. It
keeps three promises: a shown share is never more than one point from the true one; a share
above nothing never reads 0% (under 1% it reads "<1%"); and only all of it reads 100%.
Within those, the shares add up to 100 (the "largest remainder" method). Group headings
(Liquid, Non-liquid) are rounded first, then the rows are rounded to make their heading.

| What | Of what | Where it is worked out | Where it shows |
|---|---|---|---|
| Liquid, Non-liquid | what is owned (not net worth) | `holdingLines.ts: liquidParts` | `AssetsOverview.vue` tiles, `KindBreakdown.vue` headings |
| Each owned kind | what is owned | `holdingLines.ts: kindShares` | "By kind" rows and the bar's tooltip |
| Each owed kind | what is owed | `holdingLines.ts: kindShares` | "By kind", under the line |
| Each holding | its side's total | `holdingLines.ts: holdingShares` | `HoldingList.vue` / `HoldingRow.vue` |
| Owed against owned | a ratio, can pass 100% | `shares.ts: ratioPercent` | `NetWorthCard.vue` |
| Net worth change | first month's net | `highlights.ts: percentChange` via `worthHistory.ts: historySummary` | the history line's sentence |
| Spending pace | last month, same day | `highlights.ts: percentChange` | `components/home/HomePace.vue` |
| Spent and kept | income | `highlights.ts: incomeShareWords` | `MonthCard.vue` (`showShares`), `HomePhoneTop.vue`, `HomeLeftover.vue` |
| Each category | the shown slices | `sharePercents` | `components/categories/CategoryDonut.vue` legend |

Spending more than income: spending reads past 100% and the outcome says "Over income by
12%" in words, not with a minus sign. With no income, neither is shown.

## Diagram

```mermaid
sequenceDiagram
    actor Rina
    participant Drawer as HoldingDrawer.vue
    participant Web as web/routes/assets.py
    participant Ava as ava/api/holding_edits.py
    participant Edits as holdings/edits.py
    participant DB as Postgres
    participant Page as AssetsPage.vue

    Rina->>Drawer: flip Liquid off (HoldingLiquidChoice)
    Drawer->>Web: PATCH /api/assets/holdings/{id} {is_liquid: false}
    Web->>Web: checked_change (session + CSRF), _sent
    Web->>Ava: PATCH /v1/people/{user_id}/holdings/{id}
    Ava->>Ava: _edited: gates (use "correct"), assets on
    Ava->>Edits: change_holding
    Edits->>DB: lock row, UPDATE holdings SET is_liquid = false
    Ava->>DB: holding_detail: load_holdings (join kind_liquidity)
    Ava-->>Web: detail, is_liquid_chosen false, line.is_liquid false
    Web-->>Drawer: forwarded as it came
    Drawer->>Page: emit changed
    Page->>Web: GET /api/assets/worth
    Web->>Ava: GET /v1/people/{user_id}/worth
    Ava->>DB: worth_for: load_holdings, worth_on (is_liquid per line)
    Ava-->>Page: liquid 50 jt, not_liquid 50 jt, lines
    Page->>Page: liquidParts, kindShares (Savings split in two), sharePercents
```

## Side paths

- **A switch for a whole kind.** In Account, `components/assets/KindLiquidityList.vue` lists
  each owned fixed kind (from `customKinds.fixed.owned`) with its answer from
  `fixed_liquid`. Flipping one calls `customKinds.ts: chooseFixedKindLiquidity`, which is
  `PUT /api/assets/kinds/fixed/{kind}` → `src/web/routes/assets.py: choose_kind_liquidity` →
  Yosan's `PUT /v1/people/{user_id}/holdings/kinds/fixed/{kind}`
  (`src/ava/api/holding_kinds.py: choose_liquidity`) → `src/ava/holdings/kind_liquidity.py:
  choose_kind_liquidity`. That is an insert-or-update on (person, kind), so a second answer
  replaces the first. A kind she never touched has no row and keeps Yosan's default.
  `fixed_kind_answers` fills in the default when listing. The table's triggers make the
  sheet due and Ask's cached answers stale, so neither shows the old Liquid figure.
- **Which wins.** The holding's own answer beats the kind's. If Rina later switches Savings
  off for the whole kind, "Tabungan harian" goes non-liquid but the deposit stays as she set
  it. "Follow its kind" in the drawer sends `is_liquid: null`, which clears the holding's
  own answer.
- **A loan.** `PUT .../fixed/loan` is refused with `not_owned` (a 422, `api/problems.py`).
  The Account list never shows a loan, because it only lists owned kinds.
- **The person's own kinds.** Their switch (D95, migration 0057) still lives on the kind.
  An own kind is stored as kind `other`, but `_kind_answer` reads the own kind's switch
  first, so a `kind_liquidity` row for `other` never touches it.
- **Bonds from chat.** "obligasi", "sukuk", "SBN", 債券 and 国債 always read as bonds
  (`src/ava/parsing/holding_words.py: HOLDING_KINDS`). "bond" and "bonds" count only when
  the message is plainly a holding ("aset bonds 10jt") or has a have-word ("punya bond 5jt")
  (`PLAIN_HOLDING_KINDS`, used by `parsing/holdings.py: _kind_of`). "nonton james bond 50rb"
  stays spending.
- **A name twin.** If Rina made her own kind "Obligasi" before D103, it stays. Yosan's kind
  then reads "Obligasi (Yosan)" in the web (`customKinds.ts: fixedKindName`) and in the
  bot's kind buttons (`src/bot/asset_cards.py: kind_buttons`, `asset_lines.py: AssetLines.kind_twin`).
  Her old holdings under her own kind count as before, until she moves them.
- **Adding a holding can't set its own answer.** `NewHoldingFields` has no `is_liquid`. It
  starts by following its kind, and the drawer is where it changes.
- **Holdings deletion.** `src/ava/holdings/deletion.py: delete_holdings_now` now also
  deletes the person's `kind_liquidity` rows, and `src/ava/deletion/restore_list.py:
  HOLDINGS_TABLES` lists it, so a restore from backup deletes them again.
- **Telegram's `/aset` and Ask** don't show the liquid split yet (docs/guide/assets-web.md).

## The migration (0065)

`migrations/versions/0065_liquid_choices_and_bonds.py` (revises 0064).

- **Up:** replaces the kind CHECK on `holdings` and `holding_drafts` with one that includes
  `bonds`; adds `holdings.is_liquid` (nullable boolean; null follows the kind); creates
  `kind_liquidity` (person, kind, `is_liquid`, `created_at`, primary key on person and kind,
  deleted with the person); grants the app role read and write on it, with row security
  so each person sees only their own rows (the `owner_only` policy, as
  `custom_holding_kinds`); and adds two triggers, so a change makes the person's sheet due
  and raises their Ask answers' version, as a custom kind's switch does.
- **Nothing stored changes.** No existing holding is moved or guessed at. A holding already
  under Lainnya ("other") stays there until its owner moves it.
- **Down:** drops the table (its policy and triggers go with it) and the column, moves `bonds` holdings back to `other`, clears a
  bonds draft's kind (so the bot asks again), and removes `kind` from a draft's saved
  changes when it was `bonds`. `tests/repo/test_migration_0065.py` checks a down then up
  leaves nothing 0064 can't read.

## Safety rules

| Rule | Where (file: function) |
|---|---|
| What is owed is never liquid | `src/ava/holdings/worth.py: is_liquid` |
| An owed holding keeps no liquid answer | `src/ava/holdings/edits.py: change_holding` |
| A loan has no kind switch (`not_owned`) | `src/ava/holdings/kind_liquidity.py: choose_kind_liquidity` |
| The browser never names a person; writes need the CSRF token | `src/web/routes/assets.py: _people_path`, `src/web/sessions.py: checked_change` |
| Both switches are corrections, so a Freeze leaves them open | `src/ava/api/holding_edits.py: change`, `src/ava/api/holding_kinds.py: choose_liquidity` (`use="correct"`) |
| Assets must be switched on | `holding_edits.py: _edited`, `holding_kinds.py: _gated` |
| The holding row is locked and filtered by owner | `src/ava/holdings/edits.py: locked_holding` |
| One rule for page, sheet and API | `worth.py: is_liquid`, used by `worth_on`, `sheet/render/summary.py`, `sheet/render/holdings.py` |
| A holdings deletion takes the kind answers too | `src/ava/holdings/deletion.py: delete_holdings_now`, `restore_list.py: HOLDINGS_TABLES` |
| A shown percent is never 0% for something, nor 100% short of all | `web/src/lib/shares.ts: sharePercents`, `ratioPercent` |
| Each person sees only their own kind answers | `migrations/versions/0065_liquid_choices_and_bonds.py` (row security), `tests/ava/database/test_row_security.py` |
| No migration guesses at people's data | `migrations/versions/0065_liquid_choices_and_bonds.py` |

## Where to change things

- To change which fixed kinds are liquid by default, edit `LIQUID_KINDS` in
  `src/ava/holdings/worth.py`.
- To change the order of the liquid rule, edit `is_liquid` in `src/ava/holdings/worth.py`.
- To add another fixed kind like bonds: `HoldingKind` in `src/ava/metadata/vocabulary.py`,
  the names in `src/ava/holdings/kind_names.py: FIXED_KIND_NAMES`, `HOLDING_KINDS` and
  `LOOKS` in `web/src/lib/holdingKinds.ts`, `assets.kinds` in the three
  `web/src/i18n/*/assets.ts` files, and a migration that replaces the kind CHECKs (as 0065).
- To change which chat words mean bonds, edit `HOLDING_KINDS` or `PLAIN_HOLDING_KINDS` in
  `src/ava/parsing/holding_words.py`, and add cases to `parsing/holdings_corpus/dev.jsonl`.
- To change the switch's wording, edit `assets.liquid.*` in `web/src/i18n/{id,en,ja}/assets.ts`.
- To change how percents round, edit `web/src/lib/shares.ts`.
- To change the "(Yosan)" mark, edit `assets.kindTwin` (web) and `kind_twin` in
  `src/bot/asset_lines.py`.
- To change the sheet's hidden column, edit `LIQUID_GROUP` in
  `src/ava/sheet/render/holding_rows.py` (P is A6b's row key, so leave P alone).

## Glossary

- **Liquid**: money you can spend now, or sell within a few days. Decided per holding by
  `worth.py: is_liquid`.
- **Fixed kind**: one of Yosan's own kinds (Savings, Gold, Bonds...), as opposed to a kind
  the person made (D61). Listed in `kind_names.py`.
- **`kind_liquidity`**: the table of a person's answers for fixed kinds, one row per kind
  they changed. `src/ava/content/asset_tables.py`.
- **`holdings.is_liquid`**: one holding's own answer. Null means "follow its kind". Loaded as
  `Holding.is_liquid_chosen`.
- **`is_kind_liquid`**: the person's answer for a holding's kind, whichever kind it is.
  `worth_store.py: _kind_answer`.
- **Split kind**: a kind whose holdings answer differently, so it shows under both headings.
  `holdingLines.ts: totalsByKind`.
- **Largest remainder**: rounding every share down, then giving the leftover points to the
  ones that lost most, so they add up to 100. `shares.ts: roundToTotal`.
- **Ratio percent**: one amount against another it isn't part of (owed against owned), so it
  may pass 100%. `shares.ts: ratioPercent`.
- **Name twin**: one of the person's own kinds with the same name as a fixed kind; the fixed
  one gets "(Yosan)". `customKinds.ts: fixedKindName`.
