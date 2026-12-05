-- One row per request. Owners appear only as keyed pseudonyms (dim_owner), never as ids.
-- On BigQuery (ADR-001) the table is split by day and sorted by kind and context:
-- the dashboard's questions filter on a date range and slice by those two, so a
-- query reads only the days it asks for. DuckDB has no partitions; the settings
-- are left out there.
{{ config(
    partition_by={'field': 'day', 'data_type': 'date'} if target.type == 'bigquery' else none,
    cluster_by=['kind', 'context'] if target.type == 'bigquery' else none,
) }}
select
    o.request_id,
    {{ owner_key('o.user_id', 'o.business_id') }} as owner_key,
    cast(o.started_at as date) as day,
    {{ dbt.date_trunc('hour', 'o.started_at') }} as hour,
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
