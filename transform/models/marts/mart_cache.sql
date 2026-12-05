-- Grain: day. Cache hit rate, and the estimated model cost the hits saved:
-- each hit is priced at that day's average cost of an answered, uncached question.
with asks as (
    select * from {{ ref('fct_requests') }} where kind = 'ask' and status != 'refused'
)
select
    day,
    count(*) as questions,
    count(case when cache_hit then 1 end) as cache_hits,
    count(case when cache_hit then 1 end) / count(*) as hit_rate,
    count(case when cache_hit then 1 end)
        * coalesce(avg(case when not cache_hit and status = 'succeeded' then cost_microusd end), 0)
        / 1e6 as estimated_saved_usd
from asks
group by day
