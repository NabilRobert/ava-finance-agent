select
    cast(deletion_id as uuid) as deletion_id,
    owner_kind,
    cast(owner_id as uuid) as owner_id,
    deleted_at,
    schema_version,
    updated_at
from {{ source('ava', 'raw_deletions') }}
