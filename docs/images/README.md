# Screenshots

Taken on 2026-12-08 on localhost, from synthetic data only: the real runs' made-up people
(`src/world/ledgers.py`, seed 19) with a dozen made-up December entries for one of them,
"Sari Sample". No real person, entry or amount appears. The web shots are the built page
served by `ava-web` at 2000 px wide (1280 px at 1.5625x) or 555x1200 on a phone; the
dashboard is `docker compose up`'s synthetic week. WebP, under 150 KB each.

| File | What it shows |
|---|---|
| `yosan-home.webp` | Home: this month's card (Total, Spent, Income), where the money went, the last 12 months |
| `yosan-ask-cited-answer.webp` | Ask: a question answered from the person's own entries, the entries it used listed under it |
| `yosan-draft-card.webp` | Ask: "kopi susu 35rb jam 8.15" read into a draft with its time, waiting for Save |
| `yosan-entries.webp` | Catatan on a desktop: dates with their year and time, categories, receipts |
| `yosan-phone-home-id.webp` | Home on a phone, in Indonesian |
| `yosan-phone-entries-id.webp` | Catatan on a phone, in Indonesian |
| `yosan-dashboard-reliability.webp` | The Evidence dashboard's reliability page: failure rate by kind, refusals by day |
| `yosan-dashboard-speed.webp` | The Evidence dashboard's speed page: p95 by hour, and the 10x hour |
