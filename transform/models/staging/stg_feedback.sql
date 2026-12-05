select
    cast(request_id as {{ id_type() }}) as request_id,
    rating,
    schema_version,
    updated_at
from {{ source('ava', 'raw_feedback') }}
