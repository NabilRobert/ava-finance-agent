"""What the hourly health check alerts on, besides failed runs (phase 4, section 5).

- Freshness: Ava's newest row is over 2 hours old, so Ava may have stopped writing.
- A failure-rate spike: Ava's failure rate in the newest hour reaches twice its normal
  over the 7 days before. "Newest hour" is the data's, not the clock's, so a backfill of
  old data judges old hours; quiet hours are skipped, since 1 failure in 3 is noise.
- Warn checks: a dbt test that only warns (the hourly volume far from usual); reported by
  the dbt step itself, which is where dagster-dbt hands over the test results.

Each problem has a stable key, so the alert log can hold back repeats (alerts.py).
"""

from dataclasses import dataclass

import duckdb

SPIKE_FACTOR = 2.0  # phase 4: twice the 7-day normal
MIN_REQUESTS_FOR_A_RATE = 20  # below this, an hour's failure rate is noise
NORMAL_WINDOW_DAYS = 7  # also written into SPIKE_SQL

# The newest hour's failures and runs, and the pooled rate of the 7 days before it
# (a pooled rate: failures over runs, never an average of hourly rates).
SPIKE_SQL = """
WITH ran AS (
    SELECT hour, status FROM fct_requests WHERE status != 'refused'
), newest AS (SELECT max(hour) AS hour FROM ran)
SELECT
    count(*) FILTER (WHERE r.hour = n.hour AND r.status = 'failed'),
    count(*) FILTER (WHERE r.hour = n.hour),
    count(*) FILTER (WHERE r.hour < n.hour AND r.status = 'failed'),
    count(*) FILTER (WHERE r.hour < n.hour)
FROM ran r, newest n
WHERE r.hour >= n.hour - INTERVAL 7 DAY
"""


@dataclass(frozen=True)
class Problem:
    key: str  # stable across runs, for holding back repeats
    text: str  # the alert; names and counts only


STALE_SOURCE = Problem(
    "freshness:raw_requests",
    "🟡 Ava pipeline: Ava's newest request is over 2 hours old. Ava may have stopped writing.",
)


def failure_rate_spike(warehouse: duckdb.DuckDBPyConnection) -> Problem | None:
    """A problem if the newest hour fails at twice the normal rate or more."""
    row = warehouse.execute(SPIKE_SQL).fetchone()
    if row is None:
        return None
    failed_now, ran_now, failed_before, ran_before = (int(value or 0) for value in row)
    if ran_now < MIN_REQUESTS_FOR_A_RATE or ran_before == 0 or failed_before == 0:
        return None
    rate_now, normal = failed_now / ran_now, failed_before / ran_before
    if rate_now < SPIKE_FACTOR * normal:
        return None
    return Problem(
        "failure_rate_spike",
        f"🔴 Ava pipeline: Ava failed {failed_now} of {ran_now} requests in its newest hour "
        f"({rate_now:.0%}), against a normal {normal:.0%} over the last {NORMAL_WINDOW_DAYS} days.",
    )


def warn_check_problem(test_names: list[str]) -> Problem:
    return Problem(
        "warn_checks:" + ",".join(sorted(test_names)),
        "🟡 Ava pipeline: these checks warned and the run carried on: "
        + ", ".join(sorted(test_names)),
    )
