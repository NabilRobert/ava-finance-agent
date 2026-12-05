-- Grain: hour x request kind. Percentiles come from request rows, never from averaging
-- other percentiles: a two-hour p95 is not the mean of two hourly p95s.
-- Time to first streamed words isn't recorded yet; it arrives with Ava's ask path (slice 3).
-- Each request carries its group's percentiles (a window, see percentile_over),
-- so the group's value is the same on every row and any_value picks it.
with timed as (
    select
        hour,
        kind,
        {{ percentile_over('duration_ms', 0.5, 'hour, kind') }} as p50_ms,
        {{ percentile_over('duration_ms', 0.95, 'hour, kind') }} as p95_ms
    from {{ ref('fct_requests') }}
    where status != 'refused'
)
select
    hour,
    kind,
    count(*) as requests,
    any_value(p50_ms) as p50_ms,
    any_value(p95_ms) as p95_ms
from timed
group by all
