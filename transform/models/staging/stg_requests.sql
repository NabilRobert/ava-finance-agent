-- One row per request, typed. The context is derived: a business id means business.
select
    cast(request_id as {{ id_type() }}) as request_id,
    cast(user_id as {{ id_type() }}) as user_id,
    cast(business_id as {{ id_type() }}) as business_id,
    case when business_id is null then 'personal' else 'business' end as context,
    kind,
    document_type,
    status,
    refusal_reason,
    cache_hit,
    trace_id,
    started_at,
    finished_at,
    {{ milliseconds_between('started_at', 'finished_at') }} as duration_ms,
    schema_version,
    updated_at
from {{ source('ava', 'raw_requests') }}
