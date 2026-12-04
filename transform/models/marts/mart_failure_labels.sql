-- Grain: one failed request. Why runs fail: the rule baseline's label now; the
-- classifier's label joins here in slice 5 and must beat the rule (phase 3).
select
    f.request_id,
    f.day,
    f.kind,
    f.context,
    f.failure_error_type as error_type,
    coalesce(l.rule_label, 'unlabelled') as rule_label
from {{ ref('fct_requests') }} as f
left join {{ ref('rule_labels') }} as l on l.error_type = f.failure_error_type
where f.status = 'failed'
