-- Grain: day x request kind x document type x context. Which fails most, and is it getting worse?
-- Refused requests never ran, so they are counted but left out of the failure rate.
select
    day,
    kind,
    coalesce(document_type, 'none') as document_type,
    context,
    count(*) as requests,
    count(case when status = 'refused' then 1 end) as refused,
    count(case when status = 'failed' then 1 end) as failed,
    count(case when status = 'failed' then 1 end)
        / nullif(count(case when status != 'refused' then 1 end), 0) as failure_rate
from {{ ref('fct_requests') }}
group by all
