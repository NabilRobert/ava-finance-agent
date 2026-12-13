# Yosan v2: asset management (research, 2026-12-08)

Research only: no code changed, nothing committed, no branch switched.
This is the options and the decisions to make, in the walk-through way:
nothing here is settled until Arthur picks it. Decision numbers would start
at D46, since D45 (dlt ingest) is on `feat/dlt-ingest`.

## What Arthur asked for (his answers)

- **Meaning:** all three of these:
  - **what I own:** cash, savings, gold, property, vehicles, money owed to me,
    investments, kept next to the spending Yosan already records;
  - **net worth over time;**
  - **depreciation of equipment.**
  He did not pick "account balances": linking each entry to the wallet it
  was paid from.
- **For whom:** both, but **people first**, since every account today is a
  person.
- **Prices from a feed or typed in:** undecided, so I researched both
  (recommendation below).

## 1. What similar apps do

| App | Where | What it does with assets | Lesson for Yosan |
|---|---|---|---|
| Money Forward ME | Japan | Bank and broker sync, plus assets typed by hand (web only). A 推移 (history) chart and a 内訳 (breakdown) per asset kind; history over a year old needs Premium. Its help warns that **editing a balance directly rewrites the past chart** | Keep value history **append-only**. A new value is a new row with a date, so the past never moves |
| Zaim | Japan | Household ledger. An asset course with account balances (sync-led) | Sync is what Japanese apps compete on; Yosan won't (bank APIs, cost, risk) |
| Wealthfolio (AGPL-3.0, local-first) | Global | v3 added property, vehicles, collectibles, precious metals, cash and **liabilities** to its net worth page. It **flags values not updated in 90+ days as stale** | Net worth needs debts. Show "as of" dates and a stale flag |
| Ghostfolio (AGPL-3.0) | Global | Investments only (stocks, ETFs, crypto), with market prices | A portfolio tracker is a different product: leave it out |
| Firefly III (AGPL-3.0) | Global | Asset and liability *accounts* in double entry. No stocks | Full double entry is more than Yosan needs |
| Actual Budget (MIT) | Global | Off-budget accounts (balances only, no holdings) and a net worth report | Close to option A below: balances by hand, a net worth line |
| Buku Asetku, Catat Emas, Richify | Indonesia | Personal assets and net worth with a chart. Catat Emas logs gold by **weight, purchase price, vendor and date**, with Indonesian vendors' prices. Richify sums reksa dana, ORI, gold, property and BPJS into one rupiah net worth | Gold in grams is what Indonesians track. Most local apps keep spending and assets apart; Yosan could join them in one chat |
| Money Lover, Finku, PINA | Indonesia | Cash flow and budgets; assets are weak or missing | That gap is Yosan's opening |
| Mekari Jurnal, Accurate | Indonesia (SME bookkeeping) | A fixed-asset register: purchase cost and useful life in, depreciation per period out, book value shown | The business side is the standard register. SAK EMKM keeps assets at historical cost, and one study reads it as depreciating with no residual value |
| freee, MF Cloud | Japan (SME bookkeeping) | 固定資産台帳 (fixed-asset register): 定額法 and 定率法 (straight line and declining balance), 一括償却 (3 years, under ¥200k) and 少額償却 (expensed at once). The FY2026 reform raises the small-asset limit from under ¥300k to **under ¥400k** until 2029-03-31, still capped at ¥3M a year | Only matters if business ledgers ever take yen (D39 keeps them rupiah) |

**Indonesian tax groups (PMK 72/2023)** for depreciating non-building assets:

| Group | Useful life | Straight line | Declining balance |
|---|---|---|---|
| Kelompok 1 | 4 years | 25% | 50% |
| Kelompok 2 | 8 years | 12.5% | 25% |
| Kelompok 3 | 16 years | 6.25% | 12.5% |
| Kelompok 4 | 20 years | 5% | 10% |

- **Permanent buildings:** 20 years, 5%, straight line only.
- **An asset not in the annex** falls in kelompok 3.
- **Declining balance:** applies the rate to the remaining book value, and
  writes off what is left at the end of the useful life.

These make good presets: an owner picks "laptop, kelompok 1" instead of
inventing a lifetime. Many UMKM pay the final tax on turnover, so book
depreciation there is about knowing what equipment is worth, not about a tax
return. Check that before telling anyone it applies to them.

## 2. The data model it would need

It is shaped like `ledger_entries`: one owner, a person or a business (I2),
amounts as whole minor units (rule 1), and a currency on every amount (D39).

```
assets
  asset_id            uuid pk
  user_id | business_id   exactly one (CHECK, like entry_has_one_owner)
  side                owned | owed          -- owed = debts: loans, cicilan, paylater
  kind                cash | savings | e_wallet | gold | property | vehicle
                      | receivable | investment | equipment | debt | other
  name                varchar(200)          -- passes the sensitive-number check (rule 5)
  currency            char(3)               -- IDR or JPY (business: IDR only, D39)
  quantity_milli      bigint null           -- grams of gold x 1000, never a float
  quantity_unit       gram | null
  acquired_on         date null
  acquired_cost_minor bigint null           -- what it cost; depreciation starts here
  disposed_on         date null             -- sold or written off: kept, excluded from totals
  created_at, edited_at

asset_values                                -- append-only history (Money Forward's trap)
  asset_id            fk -> assets ON DELETE CASCADE
  valued_on           date
  value_minor         bigint                -- what it is worth (or owed) on that day
  source              typed | depreciation | price_feed
  request_id          uuid                  -- links to the metadata, like entries
  pk (asset_id, valued_on)

depreciation_plans                          -- business equipment only (slice 2)
  asset_id            pk, fk
  method              straight_line | declining_balance
  tax_group           kelompok_1..4 | bangunan_permanen | null
  useful_life_months  int
  starts_on           date

asset_drafts                                -- like entry_drafts: nothing saved before ✅
```

- **Net worth on a day** = for each currency, the latest value of each owned
  asset on or before that day, minus the same for debts. It is computed when
  read, not stored. At Yosan's size one query with a lateral join is
  instant, and a chart is that query over month ends. No snapshot table, and
  nothing that can go out of step.
- **Depreciated values** are computed from the plan when read. A pure
  function of about 40 lines handles both methods, tested against PMK
  72/2023's worked examples.

## 3. How it fits Yosan's design

- **Drafts confirmed with ✅ (D20, rule 2):**
  - "emas 10 gram 25jt" drafts *Gold, 10 g, Rp25.000.000*.
  - "motor sekarang 12jt" drafts a new value for the motorbike.
  - A name that matches two assets asks which one, never guesses.
  - "hutang ke Budi 2jt" drafts a debt.
  - Everything is buttons: ✅, ✏️ and 🏷️ for the kind.
- **Rules first, at $0:** the existing amount parser, plus a gram reader
  (`gram`, `gr`, `g`, `グラム`) and a word list for kinds (emas/金/gold,
  motor/mobil/車, rumah/tanah/不動産, tabungan/deposito/貯金, piutang,
  hutang/cicilan/paylater/ローン). A model guess for the kind only, as in
  D31. Amounts never go to a model.
- **Telegram:** `/aset` lists assets and per-currency totals.
- **The web:**
  - an **Aset** page (資産 / Assets): grouped by kind, each with its value
    and an "as of" date, a stale badge after 90 days (Wealthfolio's idea), a
    net worth line per currency, and an edit drawer like D32's;
  - for a business, an equipment register with its depreciation schedule.
- **A monthly nudge:** "3 values are over 90 days old", from a template in
  the bot's existing loop (D42's pattern, no model, no APScheduler), and it
  can be switched off.
- **Currencies (D39):** every asset carries its own currency, and totals and
  net worth are one block per currency. No exchange rate anywhere: a person
  with rupiah savings and a yen account sees two net worths, not one
  converted number. Business ledgers stay rupiah.
- **Owner keys and row-level security (rule 3):**
  - add `assets`, `asset_values`, `depreciation_plans` and `asset_drafts`
    to migration 0021's `POLICIES`, under the `USER_OR_BUSINESS` or
    `OWNER_COLUMNS` policies;
  - Yosan's tools stay owner-locked (owner token, D11);
  - values stay plain columns like `amount_minor`, so they can be summed;
    sealing them would stop SQL totals and the model tool;
  - don't store identifiers at all: no plate numbers, certificate (SHM,
    BPKB) numbers or addresses. Extend the sensitive check with an
    Indonesian plate pattern, and say so in the form;
  - if free-text notes are wanted, seal them with the owner's key, as Ask
    threads are.
- **Ask:**
  - a new owner-locked read tool, or a view the read-only SQL tool may use,
    over latest values;
  - answers cite asset rows the way they cite entries (grounding);
  - the answer cache's data version needs triggers on the new tables (D24);
  - the offline suite (D34) gets asset questions with known answers, and the
    synthetic world gets assets.
- **The terms (D35):** asset values would go to SumoPod when someone asks
  about them, and Yosan would keep a new kind of data. That is a change in
  how data is used, so **terms version 3**, accepted again.
- **Deletion and backups (A8, rules 7–9, D44):**
  - `deletion.py: _delete_content` deletes the new tables, and `asset_values`
    cascades;
  - the deletion list is per owner, so it needs no change;
  - backups already dump every table;
  - the restore drill adds a check that a deleted owner has 0 asset rows;
  - the export ZIP adds `assets.csv` and `asset_values.csv`;
  - retention: assets stay until deleted, like entries.
- **The metadata pipeline (N4):** metadata only, as now.
  - New request kinds: `asset_draft` and `asset_value_update`. The tool name
    on Ask steps is metadata too.
  - Marts can count asset drafts confirmed, corrected and abandoned, and
    asset questions' failures and cost. **Never values, names or kinds per
    owner.**
  - It needs a schema version bump. Coordinate it with the dlt ingest on
    `feat/dlt-ingest` (D45) once that merges, so the two don't conflict.
- **The server:** a few small tables, no new process and no new dependency.
  Negligible.

## 4. What to reuse (CLAUDE.md: reuse before building)

| Candidate | Licence and upkeep | Verdict |
|---|---|---|
| Arthur's repos (grep: depreciation, penyusutan, net worth, gold price) | — | **Nothing to reuse.** The parser in `src/ava/parsing` (from financed-the-tracker) gets the gram reader |
| Wealthfolio, Ghostfolio, Firefly III, Sure (the Maybe fork) | AGPL-3.0, maintained | **Ideas only, no code:** a different stack, AGPL terms, whole apps. Take the stale flag, liabilities next to assets, and Money Forward's append-only lesson |
| Actual Budget | MIT | Ideas only (off-budget accounts, the net worth report). Its JS code isn't reusable here |
| beancount, hledger | GPL | A ledger model far heavier than needed |
| A Python depreciation library | None mature and maintained; numpy-financial has no depreciation | **Build it:** about 40 lines with tests. Plain code is lighter than a dependency here |
| py-moneyed | BSD | Not needed: Yosan already uses integer minor units with a currency |
| PMK 72/2023 annex | Government regulation, public | **Use it** as the preset table (a seed of groups and lifetimes) |
| Gold prices (IDR): Logam Mulia (Antam) | **No public API.** `ferryops/logam-mulia` is an unofficial scraper; Parse.bot is keyed, 100 credits a month | **Not now:** scraping risks the site's terms and breaks when the page changes |
| Gold prices: goldapi.io, API Ninjas, Metals-API | Free tiers need a key; daily close only, or limited | Possible later, as a *reference* price. Spot prices aren't the Antam or Tanaka retail price people actually get |
| Gold prices (JPY): Tanaka Kikinzoku | Published daily, no API | Same as Antam |
| Exchange rates (Frankfurter, etc.) | — | **Ruled out by D39** |

**Price feed or typed in (Arthur was undecided):** I recommend **typed only
in v2.**

- It costs $0.
- No outside service learns that someone holds gold.
- Nothing breaks when a page changes.
- No exchange rate sneaks in.
- Yosan never shows a moving market price, which keeps it far from looking
  like investment advice.

The data model keeps `source = price_feed` free, so a gold reference price
can come later as its own decision, if a source with clear terms turns up.

## 5. What to leave out

- **Any recommendation:** what to buy, sell or hold, whether gold "is a good
  time", returns, allocation. Yosan tracks values; it never advises.
  Investment advice needs a licence (OJK in Indonesia, 投資助言 registration
  under Japan's FIEA). The prompt gets a rule, the graders a check and the
  suite cases; asking for advice gets a fixed line.
- **Live market prices and tickers** for stocks, reksa dana and crypto. An
  investment is one typed value, like any other asset.
- **Combining currencies** into one net worth (D39).
- **Bank or broker sync, and statement import.**
- **Account balances derived from entries** (not chosen).
- **Full double entry, a balance sheet, journals or tax filing** (SPT,
  確定申告).
- **Japanese depreciation rules and yen business ledgers** (D39).
- **Loan schedules and interest, inventory (persediaan), and amortising
  intangibles.**
- **Property valuation estimates** (NJOP lookups and the like).
- **Attaching ownership documents** (SHM, BPKB, STNK): they are full of
  identity numbers.

## 6. Options

| | What | Size (rough) | Fits "people first" |
|---|---|---|---|
| **A** | Assets and debts typed in, with value history, giving net worth per currency. Personal and business ledgers share the table | The largest piece: tables, drafts, bot, web page, Ask tool, export and deletion, terms v3 | Yes |
| **B** | A plus the equipment register with depreciation (PMK groups) for business ledgers | A small addition on A: one table, one function, one web view | Second |
| **C** | A plus a gold reference price from a feed | Small code, but a new outside service and its terms | Optional, later |
| **D** | A double-entry ledger: accounts, transfers, balances derived from entries | A rewrite of how entries work | No: too big |

## 7. Recommended v2 scope

1. **Slice 1, option A for personal ledgers:**
   - assets and debts, typed in through drafts on Telegram and the web;
   - value history and per-currency net worth;
   - the stale badge and the monthly nudge;
   - the Ask tool with graders and suite cases;
   - export, deletion, row-level security and the restore drill check;
   - pipeline metadata;
   - terms v3.
   The tables already allow business owners, so slice 2 adds no migration
   for them.
2. **Slice 2, option B:** the equipment register and depreciation for
   business ledgers, rupiah only, with PMK 72/2023 presets, straight line by
   default and declining balance as a choice.
3. **Later, its own decision:** C, a gold reference price, only with a
   source whose terms allow it.

## 8. Risks

- **Advice creep:** the model says "gold is rising, buy more".
  - *Mitigation:* a prompt rule, a grader that flags advice, suite cases and
    a fixed refusal line.
- **More sensitive data:** a list of what someone owns says more than their
  spending does.
  - *Mitigation:* no identifiers, row-level security, notes sealed with the
    owner key, export and deletion from day one, terms v3.
- **Stale values mislead:** a motorbike typed in a year ago.
  - *Mitigation:* every value shows its date, plus the stale badge and the
    nudge.
- **Double counting:** "beli emas 2.6jt" logged as spending *and* as an
  asset.
  - *Mitigation:* say so in the help pages. Linking entries to assets is a
    decision below.
- **Currency confusion:** two net worths for someone holding both.
  - *Mitigation:* the Rp / ¥ switch that already exists.
- **Clashing with the dlt ingest work:** new request kinds and a schema bump.
  - *Mitigation:* start after `feat/dlt-ingest` merges.
- **Scope creep into accounting.**
  - *Mitigation:* the leave-out list above as the stop line.

## 9. Decisions Arthur would make

1. **Debts in v2?** Net worth means little without them. *Recommend: yes,
   in the same table, `side = owed`.*
2. **Price feed or typed in?** *Recommend: typed only in v2; a gold
   reference price later as its own decision.*
3. **Link entries to assets?** For example, after ✅ on "beli emas…", offer
   "add as an asset too?". *Recommend: not in slice 1. Spending stays
   spending; revisit once people use assets.*
4. **May Yosan's model see asset values (Ask about assets)?** That requires
   terms v3 and everyone accepting again. *Recommend: yes. The alternative
   is assets only on the web page and in templates, with no model, which
   still needs a terms update for storing them.*
5. **Depreciation presets:** PMK 72/2023 groups, or a free useful life?
   *Recommend: the groups as presets, a free life allowed, straight line by
   default.*
6. **A personal vehicle's value:** typed only, or an estimate that falls
   each year? *Recommend: typed only. An estimate looks like a valuation.*
7. **The monthly stale nudge on Telegram:** on by default? *Recommend: on,
   with an off switch like `/summary off`.*
8. **Order:** start slice 1 after `feat/dlt-ingest` merges? *Recommend:
   yes.*

## Sources

- Money Forward ME: [App Store](https://apps.apple.com/jp/app/id594145971),
  [help on assets typed by hand](https://support.me.moneyforward.com/hc/ja/articles/56955621652889),
  [the assets screen](https://support.me.moneyforward.com/hc/ja/articles/4407283942681)
- Zaim: [App Store](https://apps.apple.com/JP/app/id445850671)
- Wealthfolio: [GitHub](https://github.com/wealthfolio/wealthfolio),
  [v3.0.0 release](https://newreleases.io/project/github/afadil/wealthfolio/release/v3.0.0)
- Ghostfolio, Maybe and Sure: [comparison](https://dev.to/selfhostingsh/ghostfolio-vs-maybe-2ma1)
- Firefly III and Actual Budget: [comparison](https://beancount.io/blog/2026/07/26/firefly-iii-vs-actual-budget-self-hosted-open-source-budgeting-guide)
- Indonesian apps: [Catat Emas](https://apps.apple.com/app/id6760682683),
  [Buku Asetku](https://play.google.com/store/apps/details?id=dev.isdev.asetku),
  [Richify](https://www.richify.ai/id),
  [Finku](https://apps.apple.com/id/app/finku-budget-money-manager/id1587320325)
- Mekari Jurnal: [fixed-asset management](https://www.jurnal.id/id/fitur/akuntansi/manajemen-aset/)
- freee: [fixed-asset register for sole traders](https://support.freee.co.jp/hc/ja/articles/202847080)
- Japan's FY2026 small-asset reform: [Ministry of Finance outline](https://www.mof.go.jp/tax_policy/tax_reform/outline/fy2026/08taikou_03.htm),
  [SME Agency](https://www.chusho.meti.go.jp/zaimu/zeisei/tokurei/syougaku_shisan.html),
  [Yayoi](https://www.yayoi-kk.co.jp/lawinfo/detail.20260407/)
- PMK 72/2023: [DJP press release](https://www.pajak.go.id/id/siaran-pers/pmk-72-tahun-2023-terbit-berikut-pokok-aturannya),
  [annex](https://pajak.go.id/sites/default/files/Lampiran%20PMK72TAHUN2023.pdf),
  [DDTC on assets not in the annex](https://news.ddtc.co.id/berita/nasional/1795948/harta-tidak-masuk-lampiran-pmk-722023-penyusutan-pakai-kelompok-3)
- SAK EMKM: [IAI exposure draft](https://www.iaiglobal.or.id/v03/files/draft_ed_sak_emkm_kompilasi.pdf)
- Gold price sources: [ferryops/logam-mulia](https://awesome.ecosyste.ms/projects/github.com%2Fferryops%2Flogam-mulia),
  [Parse.bot Logam Mulia API](https://parse.bot/marketplace/2499ad05-306e-45ef-9995-152264709462/logammulia-com-api),
  [API Ninjas gold price](https://api-ninjas.com/api/goldprice)

## Addendum (2026-12-13): Arthur wants fetched prices for currencies and gold

Arthur: "for things like dollars and gold it fetches the actual price." This replaces
the "typed only" recommendation above for those kinds. Everything else stays typed.

- **It conflicts with D39** ("no exchange rate anywhere"). Valuing a dollar or gold
  holding needs a rate. A new decision would amend D39 for **holdings only**: entries,
  budgets and spending totals stay unconverted.
- **Sources found (unchecked against their terms; check before choosing):**
  - Currencies: [Frankfurter](https://frankfurter.dev/): no key, MIT, can be
    self-hosted, daily reference rates from central banks (ECB and others), not live
    quotes. Confirm that IDR and JPY are covered, from its `/v2/providers` listing.
  - Gold spot (XAU/USD), no key: [xaus.com](https://xaus.com/api/),
    [goldprice.dev](https://goldprice.dev/docs) (15-minute delay, 10 a minute),
    [Standard Bullion](https://standardbullion.com/market-data) (attribution required).
  - Retail gold (the price people actually buy and sell at):
    - Antam publishes a sell and a buyback price daily on logammulia.com, about 8% apart
      (Rp2.54m and Rp2.335m a gram on 2026-10-24,
      [Metro TV](https://www.metrotvnews.com/read/kM6CgEwO-harga-emas-antam-hari-ini-dijual-rp2-540-juta-buyback-rp2-335-juta-gram)).
    - Tanaka publishes 店頭小売 and 店頭買取 prices every business day
      ([LIMO](https://limo.media/articles/-/140876?page=1)).
    - **Neither has an API**: using them means scraping their pages.
- **Privacy:** one fetch a day for everyone, from the server, sending nothing about any
  person. The source learns nothing, so it is not a new recipient under D49.

### Arthur's answers (2026-12-13)

- **Fetched prices:** currencies, gold and silver. **No crypto and no stocks**, now or
  planned.
- **Gold and silver price:** from a free API (the world spot price), not shop prices
  scraped from Antam or Tanaka.
- **Net worth:** **one total** in the person's home currency. Below it, segments break
  down where each number comes from: each holding with its own amount, the rate or
  price used and its date, and the converted value.
- **What follows:** D39 is amended for holdings and net worth. Entries, budgets and
  spending totals stay unconverted.
