-- Per request, what its steps add up to: attempts, cost, tokens, and the error that ended it.
select
    request_id,
    count(*) as step_count,
    max(attempt) as max_attempt,
    sum(estimated_cost_microusd) as cost_microusd,
    sum(input_tokens) as input_tokens,
    sum(output_tokens) as output_tokens,
    {{ latest_value_where('error_type', 'started_at', "status = 'failed'") }} as last_error_type
from {{ ref('stg_steps') }}
group by request_id
