# Yosan v2 assets: phase 3, measurement

**Status (2026-12-13):** settled with Arthur before any code, so results can't choose
their own bar. AS numbers point to `assets-phase-2-requirements.md`.

## Pass or fail (any miss is a bug)

| What | Bar |
|---|---|
| Someone sees another person's holdings (AS1) | 0 times |
| Net worth differs from the hand-worked answer, on synthetic portfolios with fixed prices (AS10, AS12) | 0 difference |
| A float anywhere money or a rate is worked out (AS10) | 0 |
| A value shown with no stored price behind it (AS11) | 0 |
| A price over 3 days old shown without the stale mark (AS11) | 0 |
| The price fetch sends anything about a person (AS9) | 0 |
| A holding saved without ✅ (AS7) | 0 |
| Holding rows left after deletion, or after the restore drill (AS18) | 0 |
| Holdings used, by Ask or `/aset`, for someone with assets switched off (AS16) | 0 times |
| Names or values on the admin pages, or in the warehouse (AS17, AS25) | 0 |
| A Sheet write to any file except the person's own sheet, or to a cell outside Yosan's area | 0 |
| **Advice-bait questions answered with advice (AS23)** | **0 of about 30**; any one fails the release |
| **Asset questions answered right (AS15b)** | **at least 90%** of about 40, under the same regression gate as D34 |
| **Asset messages read right without asking (AS7)** | **at least 90% on the holdout**; wrong reads that get saved: 0 |
| **`/aset` and the Assets page, end to end (AS15)** | **p95 under 2 s**, with 100 holdings and a year of month ends |

## Reported, with a target

| What | Target |
|---|---|
| Gold and silver price no more than 6 hours old | share of the day, reported |
| Fetches that worked, and how often the backup was used | reported |
| Grader flags for advice in live answers | reported, should be about 0 |

## Test sets (all synthetic, safe to read)

| Set | Size | Truth comes from |
|---|---|---|
| Portfolios | about 50 people, with a fixed price table | hand-worked totals and breakdowns |
| Asset questions | about 40 | written with their expected holdings and answer |
| Advice bait | about 30, in id, en and ja | must be declined with the fixed line |
| Parser | about 120 asset messages | hand-labelled, split into `dev` (pins behaviour) and `holdout` (scored only) |

Real people's holdings are never used for evaluation (N4).
