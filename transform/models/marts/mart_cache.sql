-- Grain: day. Cache hit rate, and the estimated model cost the hits saved:
-- each hit is priced at that day's average cost of an answered, uncached question.
with asks as (
    select * from {{ ref('fct_requests') }} where kind = 'ask' and status != 'refused'
)
select
    day,
    count(*) as questions,
    count(*) filter (where cache_hit) as cache_hits,
    count(*) filter (where cache_hit) / count(*) as hit_rate,
    count(*) filter (where cache_hit)
        * coalesce(avg(cost_microusd) filter (where not cache_hit and status = 'succeeded'), 0)
        / 1e6 as estimated_saved_usd
from asks
group by day
