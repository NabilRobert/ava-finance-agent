select cast(day as date) as day, dayofweek(day) as day_of_week, monthname(day) as month_name
from range(
    (select min(cast(started_at as date)) from {{ ref('stg_requests') }}),
    (select max(cast(started_at as date)) from {{ ref('stg_requests') }}) + interval 1 day,
    interval 1 day
) as days(day)
