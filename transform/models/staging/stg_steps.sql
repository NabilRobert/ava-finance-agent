select
    cast(step_id as {{ id_type() }}) as step_id,
    cast(request_id as {{ id_type() }}) as request_id,
    attempt,
    step_kind,
    status,
    error_type,
    latency_ms,
    input_tokens,
    output_tokens,
    model,
    estimated_cost_microusd,
    started_at,
    schema_version,
    updated_at
from {{ source('ava', 'raw_steps') }}
