# The flow of assets on the web: the Add form and the drawer (slice A3)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

The web's Assets page reads the same worth as `/aset`, and adds and fixes holdings
without a message to read. Each `/api/assets/...` route is a passthrough
(`src/web/routes/assets.py`) to the Yosan route for the signed-in person.

```mermaid
flowchart LR
    page["/api/assets/...<br/>web/routes/assets.py"] --> add["POST /v1/people/{id}/holdings<br/>ava/holdings/saves.py: add_holding"]
    page --> drawer["PATCH, amounts, close<br/>ava/api/holding_edits.py: _edited"]
    page --> history["GET /v1/people/{id}/worth/history<br/>worth_store.py: history_for"]
    add --> tables[(holdings + holding_amounts)]
    drawer --> edits["ava/holdings/edits.py<br/>change, fix, delete, close"]
    edits --> tables
    tables --> detail["ava/api/holding_edits.py: holding_detail"]
```

1. **Switching on from the web.** `POST /api/assets` sends `{is_on, notice_version}`;
   the web adds `channel: "web"`. `GET /v1/people/{id}/assets` now also says when
   (`chosen_at`) and where (`channel`) the newest choice was made
   (`src/ava/holdings/worth_store.py: newest_choice`).
2. **Adding a holding.** The Add form posts to `POST /v1/people/{id}/holdings`
   (`src/ava/api/holding_edits.py: add`). It's a recorded `holding_confirm` request like
   ✅ (`src/ava/holdings/saves.py: add_holding`): the draft's checks
   (`ava/holdings/changes.py: check_change`, which also refuses a kind of the other side,
   `kind_not_for_side`: a loan is owed, the rest owned; checked when either is changed,
   and again at a draft's ✅), the unit fitting the kind
   (`ava/holdings/edits.py: check_fits`), at most 100 open (adds take turns per person,
   `ava/holdings/confirm.py: insert_holding`, so a ✅ and the form at 99 can't both pass), and
   no back-dating: the first
   amount is today's (AS13). An optional `description` (at most 500 characters,
   checked for card numbers like the name) is kept with the holding; Ask never sends it
   to the model. A repeated idempotency key saves once; the web passes the
   browser's own key on when it sends one. The answer is the holding's detail (201).
3. **The drawer.** `GET /v1/people/{id}/holdings/{holding_id}` is the detail: the
   holding with its description, its rows newest first, and today's line
   (`holding_detail`); a change sending `description: null` clears it. "Jumlah baru"
   adds a dated row (`POST .../amounts`, recorded like adding). Fixing a row
   (`PATCH .../amounts/{amount_id}`) changes it in place and sets `edited_at`; deleting
   one keeps at least one (`last_amount`); closing (`POST .../close`) can't be before
   the holding was added. These are edits, like an entry's
   (`src/ava/holdings/edits.py`): the holding row is locked first, every statement is
   filtered by the owner with row-level security behind it, and another person's id
   is a 404. The answer cache hears of each change through migration 0035's triggers.
4. **The history line.** `GET /v1/people/{id}/worth/history` gives the totals at each
   month end since the first holding was added, plus today, without the lines
   (`src/ava/api/holdings.py: read_history`). With 100 holdings and 24 rows each it
   answers in well under 2 s (`tests/ava/holdings/test_worth_history_api.py`).
5. **Deleting from the web.** `POST /api/assets/deletion` asks with `channel: "web"`,
   so the switch-off row says where it was asked (`ava/api/holding_deletion.py`).
6. **Liquid and non-liquid (D95, D103).** The worth also splits what is owned into liquid
   (spendable now, or sold within a few days) and the rest. `src/ava/holdings/worth.py:
   is_liquid` decides per holding, taking the first answer there is: owed is never liquid;
   else the holding's own switch (`holdings.is_liquid`, the drawer's, loaded as
   `Holding.is_liquid_chosen`); else the person's answer for its kind (their own kind's
   switch, migration 0057, or a fixed kind's row in `kind_liquidity`, migration 0065, both
   loaded as `Holding.is_kind_liquid` by `worth_store.py: load_holdings`); else
   `LIQUID_KINDS` (cash, savings, bonds, e-wallet, foreign currency, gold, silver).
   Account sets a fixed kind's answer with `PUT .../holdings/kinds/fixed/{kind}`
   (`ava/holdings/kind_liquidity.py`); a loan has no switch. A holdings deletion takes those
   rows with the rest. `worth_on` sums the liquid
   lines into `Worth.liquid`; `not_liquid` is the rest of `owned`. `GET .../worth` sends
   both, and `is_liquid` on each line. The page shows them twice, with no new card
   (`web/src/lib/holdingLines.ts: liquidParts`, each part's share of what is owned, so
   debts never push the shares past 100%): two `StatTiles` under the net worth card
   (`components/assets/AssetsOverview.vue`), and "By kind" grouped under a Liquid and a
   Non-liquid heading, liquid kinds first on the bar, with a line on what liquid means
   (`components/assets/KindBreakdown.vue`). Every share there comes from
   `web/src/lib/shares.ts: sharePercents`, which keeps three promises: a shown share is
   never more than a point from the true one, a share above nothing never reads 0% (under
   1% it reads "<1%", from the language files), and only all of it reads 100%. Within
   those the kinds add up to 100 (largest remainder), so 995 of 1,000 reads 99% and
   "<1%". Each heading is its group's own share rounded: the sum of its rows when none
   reads "<1%", and still counting those that do, so eight liquid kinds of 0.44% read
   "<1%" each under a Liquid heading of 4%. The rows round to the heading as shown, so
   under a heading capped at 99% they make 99, never 100. A kind whose holdings answer
   differently (D103) has a row under each heading (`totalsByKind` keys by kind and
   answer), so the headings always make the Liquid tile. The Google Sheet splits the same
   way (docs/guide/google-sheet.md); Telegram's `/aset` and Ask don't show the split yet.
   The export carries all three answers: `aset.csv`'s `liquid_chosen` and `is_liquid`, and
   `aset-likuid.csv` for each kind (`src/ava/holdings/export.py`).
   One run through both switches and the percents, step by step, is
   [Liquid switches, bonds and percentages](liquid-bonds-percents.md).
7. **A percent with every number.** Wherever an amount is part of a whole it shows its
   share, from `sharePercents` as above: each owed kind of what is owed (`kindShares`), each
   holding of its side (`holdingLines.ts: holdingShares`, in `HoldingList`), each part of
   the "By kind" bar in its tooltip, and each category in the donut's legend (Home and
   Insights, `components/categories/CategoryDonut.vue`). Where it isn't a part, a change or
   a ratio stands in: what is owed against what is owned on the net worth card
   (`shares.ts: ratioPercent`, past 100% when it is more), the history's change since its
   first month (`worthHistory.ts: historySummary`) and Home's pace against the same day of
   last month (`components/home/HomePace.vue`), both from `highlights.ts: percentChange`
   and none from a start of nothing. Home's month, on the desktop card (`MonthCard` with
   `showShares`, which Insights passes too) and the phone top (`HomePhoneTop`), gives
   spending and what's left as shares of income (`highlights.ts: incomeShareWords`): "64% of
   income" and "Kept 36% of income". Within income they are two parts of it, from
   `sharePercents`, so they make 100 and a little spending reads "<1%". Past income,
   spending reads past 100% and what's left says "Over income by 12%" in words
   (`ratioPercent`). With no income there is none.
