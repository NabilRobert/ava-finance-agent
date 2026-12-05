-- Grain and meaning: transform/models/marts/mart_failure_labels.sql
select request_id::varchar as request_id, day, kind, context, error_type, rule_label
from mart_failure_labels
