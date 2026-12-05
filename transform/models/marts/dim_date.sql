-- One row per day from the first request to the last; day_of_week 0 is Sunday.
select
    cast(day as date) as day,
    {{ day_of_week('day') }} as day_of_week,
    {{ month_name('day') }} as month_name
from {{ each_day(
    "(select min(cast(started_at as date)) from " ~ ref('stg_requests') ~ ")",
    "(select max(cast(started_at as date)) from " ~ ref('stg_requests') ~ ")"
) }}
