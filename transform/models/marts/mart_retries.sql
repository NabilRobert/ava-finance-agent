-- Grain: day x step kind. How often we retry, and how often the retry rescues the step.
with per_request_step as (
    select
        day,
        step_kind,
        request_id,
        max(attempt) > 1 as was_retried,
        max(attempt) > 1 and {{ dbt.bool_or("status = 'succeeded'") }} as was_rescued
    from {{ ref('fct_steps') }}
    group by all
)
select
    day,
    step_kind,
    count(*) as requests,
    count(case when was_retried then 1 end) as retried,
    count(case when was_rescued then 1 end) as rescued,
    count(case when was_retried then 1 end) / count(*) as retry_rate,
    count(case when was_rescued then 1 end)
        / nullif(count(case when was_retried then 1 end), 0) as rescue_rate
from per_request_step
group by all
