-- One row per request. Owners appear only as keyed pseudonyms (dim_owner), never as ids.
select
    o.request_id,
    {{ owner_key('o.user_id', 'o.business_id') }} as owner_key,
    cast(o.started_at as date) as day,
    date_trunc('hour', o.started_at) as hour,
    o.context,
    o.kind,
    o.document_type,
    o.status,
    o.refusal_reason,
    o.cache_hit,
    o.trace_id,
    o.duration_ms,
    o.step_count,
    o.was_retried,
    o.rescued_by_retry,
    o.cost_microusd,
    o.input_tokens,
    o.output_tokens,
    o.failure_error_type
from {{ ref('int_request_outcomes') }} as o
