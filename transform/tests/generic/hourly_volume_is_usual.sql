{#
  Warns when the newest complete hour has far more or far fewer rows than the
  median hour of the week before it. A warning, not a block: a burst is real
  traffic, and the dashboard should show it, not hide it.
#}
{% test hourly_volume_is_usual(model, timestamp_column, ratio=5) %}
with hourly as (
    select {{ dbt.date_trunc('hour', timestamp_column) }} as hour, count(*) as row_count
    from {{ model }}
    group by 1
),
latest as (
    select hour, row_count from hourly
    where hour < (select max(hour) from hourly)  -- the last hour may still be filling
    order by hour desc
    limit 1
),
usual as (
    select {{ median_of('h.row_count') }} as median_count
    from hourly h, latest l
    where h.hour < l.hour and h.hour >= {{ days_before('l.hour', 7) }}
)
select l.hour, l.row_count, u.median_count
from latest l, usual u
where u.median_count is not null
  and (l.row_count > u.median_count * {{ ratio }} or l.row_count * {{ ratio }} < u.median_count)
{% endtest %}
