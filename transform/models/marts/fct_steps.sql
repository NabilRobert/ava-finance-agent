-- One row per step, with its request's kind and context for slicing.
select
    s.step_id,
    s.request_id,
    cast(s.started_at as date) as day,
    r.kind,
    r.context,
    s.attempt,
    s.step_kind,
    s.status,
    s.error_type,
    s.latency_ms,
    s.input_tokens,
    s.output_tokens,
    s.model,
    s.estimated_cost_microusd
from {{ ref('stg_steps') }} as s
join {{ ref('stg_requests') }} as r using (request_id)
