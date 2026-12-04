-- Grain: day x request kind x document type x context. Which fails most, and is it getting worse?
-- Refused requests never ran, so they are counted but left out of the failure rate.
select
    day,
    kind,
    coalesce(document_type, 'none') as document_type,
    context,
    count(*) as requests,
    count(*) filter (where status = 'refused') as refused,
    count(*) filter (where status = 'failed') as failed,
    count(*) filter (where status = 'failed') / nullif(count(*) filter (where status != 'refused'), 0)
        as failure_rate
from {{ ref('fct_requests') }}
group by all
