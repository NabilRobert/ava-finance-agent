-- Worked out once: each request's final outcome, and whether a retry rescued it.
select
    r.request_id,
    r.user_id,
    r.business_id,
    r.context,
    r.kind,
    r.document_type,
    r.status,
    r.refusal_reason,
    r.cache_hit,
    r.trace_id,
    r.started_at,
    r.duration_ms,
    coalesce(s.step_count, 0) as step_count,
    coalesce(s.max_attempt, 1) > 1 as was_retried,
    r.status = 'succeeded' and coalesce(s.max_attempt, 1) > 1 as rescued_by_retry,
    coalesce(s.cost_microusd, 0) as cost_microusd,
    coalesce(s.input_tokens, 0) as input_tokens,
    coalesce(s.output_tokens, 0) as output_tokens,
    case when r.status = 'failed' then s.last_error_type end as failure_error_type
from {{ ref('stg_requests') }} as r
left join {{ ref('int_request_steps') }} as s using (request_id)
