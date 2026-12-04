-- Grain: day x step kind x model. What a request costs, and which step eats it (estimates, N1).
select
    day,
    step_kind,
    coalesce(model, 'none') as model,
    count(*) as steps,
    count(distinct request_id) as requests,
    sum(input_tokens) as input_tokens,
    sum(output_tokens) as output_tokens,
    sum(estimated_cost_microusd) / 1e6 as estimated_cost_usd,
    sum(estimated_cost_microusd) / 1e6 / count(distinct request_id) as estimated_cost_per_request_usd
from {{ ref('fct_steps') }}
group by all
