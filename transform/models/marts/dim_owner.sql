-- Who owns requests, as keyed pseudonyms: the same owner always gets the same key,
-- and the key can't be turned back into an id without AVA_OWNER_PSEUDONYM_KEY.
select distinct
    {{ owner_key('user_id', 'business_id') }} as owner_key,
    context as owner_kind
from {{ ref('stg_requests') }}
