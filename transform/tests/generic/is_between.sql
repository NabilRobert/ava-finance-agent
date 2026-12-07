{#
  Fails on every row whose value is outside [min_value, max_value]; a null passes (a
  rescue rate with nothing retried is null on purpose). dbt has no range test without
  dbt_utils, and this project takes no packages (D6: a fresh clone builds offline).
#}
{% test is_between(model, column_name, min_value=none, max_value=none) %}
select {{ column_name }}
from {{ model }}
where {{ column_name }} is not null
  and (
    {% if min_value is not none %}{{ column_name }} < {{ min_value }}{% else %}false{% endif %}
    or {% if max_value is not none %}{{ column_name }} > {{ max_value }}{% else %}false{% endif %}
  )
{% endtest %}
