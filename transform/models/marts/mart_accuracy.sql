-- Grain: day x context, for thumbs. A sanity signal, not a statistic (phase 3).
-- Offline eval runs (reading and answering scores) join here when they exist.
select
    r.day,
    r.context,
    count(*) as rated_answers,
    count(*) filter (where f.rating = 'up') as thumbs_up,
    count(*) filter (where f.rating = 'up') / count(*) as thumbs_up_share
from {{ ref('stg_feedback') }} as f
join {{ ref('fct_requests') }} as r using (request_id)
group by all
