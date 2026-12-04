-- Grain: day x reason. Which gate refuses what, and when capacity ran out (overloaded).
with daily as (
    select day, count(*) as requests from {{ ref('fct_requests') }} group by day
)
select
    f.day,
    f.refusal_reason,
    count(*) as refusals,
    count(*) / any_value(d.requests) as share_of_requests
from {{ ref('fct_requests') }} as f
join daily as d using (day)
where f.status = 'refused'
group by all
