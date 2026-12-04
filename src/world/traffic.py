"""How many requests arrive in each hour, including the 10x burst hour (N6)."""

from datetime import datetime

BURST_MULTIPLIER = 10
HOURS_PER_DAY = 24

# Share of a day's requests per hour of the day: quiet at night, busy at lunch
# and in the evening. Sums to 1.
HOURLY_SHARE = (
    0.010, 0.006, 0.004, 0.004, 0.006, 0.012, 0.025, 0.040,
    0.050, 0.055, 0.058, 0.062, 0.080, 0.075, 0.055, 0.052,
    0.050, 0.055, 0.075, 0.080, 0.064, 0.042, 0.025, 0.015,
)  # fmt: skip


def requests_in_hour(
    hour_start: datetime, requests_per_day: int, burst_hour: datetime | None
) -> int:
    """A normal hour follows the daily curve; the burst hour gets 10x an average hour."""
    if burst_hour is not None and hour_start == burst_hour:
        return BURST_MULTIPLIER * requests_per_day // HOURS_PER_DAY
    return round(requests_per_day * HOURLY_SHARE[hour_start.hour])
