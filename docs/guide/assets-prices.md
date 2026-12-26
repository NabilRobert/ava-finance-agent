# The flow of prices and net worth: Yosan v2's assets (slice A1)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

Yosan v2 keeps what a person owns and owes next to their spending (D51-D58,
`docs/planning/assets-slice-plan.md`). Slice A1 is the base: the tables, the price
fetch and the worth function. The web's Assets page is open; Telegram's `/aset` still
waits for `BOT_ASSETS_OPEN` (`src/bot/settings.py`, off by default).

```mermaid
flowchart LR
    cron["server cron, every 6 hours"] --> fetch["ava fetch-prices<br/>price_fetch.py: run_fetch_prices"]
    fetch -->|main, then backup| sources["price_sources.py<br/>Frankfurter · goldprice.dev · exchange-api"]
    fetch --> prices[(prices + price_fetches)]
    holdings[(holdings + holding_amounts)] --> store["worth_store.py: worth_for"]
    prices --> store
    store --> worth["worth.py: worth_on<br/>lines → owned, owed, net"]
```

1. **The fetch.** The server's cron runs `ava fetch-prices` every 6 hours
   (`docs/deploy.md`). `src/ava/holdings/price_fetch.py: fetch_prices` asks Frankfurter for the
   listed currencies and goldprice.dev for gold and silver; whatever fails or is missing
   (Frankfurter has no riyal) comes from fawazahmed0's exchange-api. Each answer is read
   straight into `Decimal` (`src/ava/holdings/price_sources.py`). It stores one row per unit and
   home currency in `prices`, never overwriting, and one `price_fetches` row per half.
   When both sources of a half fail, the last prices stay and the admin gets one alert
   until a fetch works again.
2. **The holdings.** `holdings` (what it is, its unit, an optional yearly rate and
   description) and
   `holding_amounts` (dated amounts, never overwritten) are one person's only, behind
   row-level security (migration 0031). `feature_choices` records each switch of the
   opt-in; the newest row is the setting.
3. **The worth.** `src/ava/holdings/worth_store.py: worth_for` reads nothing while assets are
   off. Otherwise it loads the person's holdings and a price book, and
   `src/ava/holdings/worth.py: worth_on` values each line: a quantity times the last price on or
   before the day, or a typed value (grown monthly by the person's own rate, marked as an
   estimate) times the rate into the home currency. Each line is rounded once, half up;
   the totals are the sum of the lines. `worth_history` does the same at each month end.
