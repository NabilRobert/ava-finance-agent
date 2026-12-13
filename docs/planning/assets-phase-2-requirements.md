# Yosan v2 assets: phase 2, requirements

**Status (2026-12-13):** settled with Arthur, group by group. Phase 1:
`assets-phase-1-brief.md` in this folder.

## Group 1: what a holding is and how it gets in (settled 2026-12-13)

- **AS1 Owner:** each holding has one owner, a person in v2, and only that owner
  sees it. Every query is filtered by owner, with row-level security behind it.
- **AS2 Side and kind:** a holding is **owned** or **owed**. Its kind comes from a
  fixed list: cash, savings, e-wallet, foreign currency, gold, silver, property,
  vehicle, money owed to me, loan or debt, other.
- **AS3 Name:** at most 200 characters, and it passes the sensitive-number check
  (rule 5). No plate or certificate numbers are kept.
- **AS4 Priced holdings:**
  - Foreign currency, gold and silver store a quantity, never a value. They're
    valued at the day's price.
  - Quantities are whole minor units: cents of a currency, milligrams of metal.
  - **Currencies come from a short list:** IDR, JPY, USD, SGD, EUR, AUD, CNY,
    MYR and SAR. More are added when asked.
  - **Gold and silver are in grams only.**
- **AS5 Typed holdings:** they store a value in one of the listed currencies. A
  value in a currency other than the home one is converted for the total.
- **AS6 History:**
  - An update adds a new dated row, so past totals never change by themselves.
  - **A mistyped value can be edited or deleted** in an edit drawer, as entries can
    (D32).
- **AS7 Drafts:**
  - Holdings are added and updated as drafts confirmed with ✅, on Telegram and the
    web.
  - If something is unclear, Yosan asks (rule 2).
  - Amounts are read by the rules, never by a model.
  - **When the words don't give the kind, the person picks it from buttons.** No
    model is used, and the name never leaves the server.
- **AS8 Closed holdings:** a holding that's sold or paid off stays in history and
  leaves the current total.

## Group 2: prices and the net worth total (settled 2026-12-13)

- **AS9 Fetch:**
  - **Prices are fetched a few times a day**, about every 6 hours: the listed
    currencies against IDR and JPY, and gold and silver per gram.
  - They're kept in one shared prices table with no owner on it. Each price has its
    time and source.
  - Nothing about anyone is sent.
  - Central-bank rates change about once a day, so in practice only gold and silver
    move between fetches.
- **AS10 Exact money:**
  - Rates are exact decimals, never floats.
  - Each holding is rounded once, to whole home-currency units, before the values
    are added up.
- **AS11 Failed fetch:**
  - Yosan keeps the last price and shows its date, and never makes a price up.
  - It alerts the admin.
  - **A price over 3 days old is marked stale** in the breakdown ("price from N days
    ago").
- **AS12 Total:**
  - Net worth is owned minus owed, in the home currency.
  - The breakdown is grouped by kind. Each holding shows its own amount, the rate or
    price used with its time and source, and the converted value.
  - It also shows the owned and owed subtotals.
- **AS13 History:**
  - **One point per month end plus today**, each valued with the last price of that
    day.
  - **A holding counts from the day it was added**, with no back-dating and no old
    prices.
- **AS14 Changing home currency:** the total and history are shown again in the new
  currency. They're worked out when read, so nothing stored changes.
- **AS15 Where:**
  - the web Assets page: total, breakdown and history;
  - Telegram's `/aset`;
  - Ask.

## Group 3: consent, privacy and deletion (settled 2026-12-13)

- **AS16 Opt-in:**
  - Assets are off by default.
  - Switching them on shows a short notice in id, en and ja: what's kept, who sees it,
    and that **Ask sends the holdings it uses (names, amounts, values) to the model at
    SumoPod**.
  - The choice is recorded with the notice's version, the channel and the time.
  - **Switching off asks once: keep them hidden, or delete them** after the 3-day
    grace.
- **AS17 Who sees it:**
  - Only the owner sees holdings.
  - **The admin sees only whether assets are on or off** for a person: never names,
    values or how many holdings.
  - The pipeline sees counts and steps, never names, kinds or values per person.
- **AS15a Telegram:** `/aset` shows the total **and** the breakdown.
- **AS15b Ask** answers asset questions, on Telegram and the web, for people who have
  switched assets on.
- **AS18 Deletion:**
  - "Delete my data" removes holdings and their history after the 3-day grace.
  - Backups and the deletion list need no change.
  - The restore drill checks that 0 holding rows are left.
- **AS19 Export:** the ZIP adds the holdings and their value history as CSV, with the
  price used for each value.

## Appreciation and depreciation of typed holdings (settled 2026-12-13)

Arthur asked about land going up and vehicles going down in value.

- **AS20 Purchase price and date:** optional on any holding. When given, Yosan shows
  the change since buying: "bought for Rp300jt in 2020, now Rp420jt (+40%)". The
  history line still starts the day the holding is added (AS13).
- **AS21 The person's own yearly rate:**
  - Optional on typed holdings, **set by the person**: for example +8% a year for land
    or −15% a year for a motorbike.
  - Yosan compounds it monthly from the latest typed value (or the purchase price), as
    an estimate.
  - A typed value always wins, and the rate carries on from it.
  - Yosan never picks or suggests a rate.
- **AS22 Estimates count in the total, marked:** the breakdown labels the line
  "estimate (your +8%/yr)", so every number shows where it comes from.

## Group 4: no advice, the pipeline, limits and cost (settled 2026-12-13)

- **AS23 No advice:**
  - Yosan never tells anyone to buy, sell or hold, never predicts prices and never
    says it's "a good time".
  - It may state facts about the person's own holdings ("your gold is worth Rp1.2jt
    more than last month").
  - **It's enforced by a prompt rule and a grader:** the model answers advice
    requests with a fixed line in the person's language, a grader flags any answer
    that advises, and the suite tests it. There's no word check before the model.
- **AS24 The offline suite** gets asset questions with known answers, plus bait
  questions that must be declined.
- **AS25 The pipeline:**
  - New request kinds and refusal reasons, counted.
  - Price fetches traced and counted (worked or failed, how stale).
  - Never a holding's name, kind or value per person.
- **AS26 Limits:**
  - **At most 100 holdings per person.**
  - A yearly rate between −50% and +50%.
  - Holding drafts share the 30-entries-per-10-minutes limit.
- **AS27 Cost and sources:**
  - $0: no model in drafts, and free price APIs with no card.
  - **One backup source:** if the main one fails, the second is tried, and the
    breakdown names the source used.
  - Ask stays under the existing cap.
- **AS28 Daily summary:** unchanged. **No net worth in it**; that lives on `/aset` and
  the web.

**Phase 2 is complete.** Next: phase 3, measurement.
