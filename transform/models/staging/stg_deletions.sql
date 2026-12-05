select
    cast(deletion_id as {{ id_type() }}) as deletion_id,
    owner_kind,
    cast(owner_id as {{ id_type() }}) as owner_id,
    deleted_at,
    schema_version,
    updated_at
from {{ source('ava', 'raw_deletions') }}
