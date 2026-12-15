-- One row per half of each price fetch (D53): currencies or metals, and how it went.
select
    cast(fetch_id as {{ id_type() }}) as fetch_id,
    price_group,
    source,
    used_backup,
    worked,
    fetched_at,
    schema_version,
    updated_at
from {{ source('ava', 'raw_price_fetches') }}
