-- Grain: hour x request kind. Percentiles come from request rows, never from averaging
-- other percentiles: a two-hour p95 is not the mean of two hourly p95s.
-- Time to first streamed words isn't recorded yet; it arrives with Ava's ask path (slice 3).
select
    hour,
    kind,
    count(*) as requests,
    quantile_cont(duration_ms, 0.5) as p50_ms,
    quantile_cont(duration_ms, 0.95) as p95_ms
from {{ ref('fct_requests') }}
where status != 'refused'
group by all
