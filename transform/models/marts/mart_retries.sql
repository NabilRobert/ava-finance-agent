-- Grain: day x step kind. How often we retry, and how often the retry rescues the step.
with per_request_step as (
    select
        day,
        step_kind,
        request_id,
        max(attempt) > 1 as was_retried,
        max(attempt) > 1 and bool_or(status = 'succeeded') as was_rescued
    from {{ ref('fct_steps') }}
    group by all
)
select
    day,
    step_kind,
    count(*) as requests,
    count(*) filter (where was_retried) as retried,
    count(*) filter (where was_rescued) as rescued,
    count(*) filter (where was_retried) / count(*) as retry_rate,
    count(*) filter (where was_rescued) / nullif(count(*) filter (where was_retried), 0) as rescue_rate
from per_request_step
group by all
