-- Grain: day x price group (currencies, metals). Phase 3's price numbers (D53: a fetch
-- every 6 hours, with a backup):
--   fresh_share: the share of the measured day during which the group's latest worked
--     price was at most 6 hours old. A worked fetch keeps the price fresh for 6 hours,
--     or until the next worked fetch; a failed one refreshes nothing.
--   worked_share and backup_share: of the day's fetches tried, those that worked, and
--     those the backup source served. Null on a day with no fetch.
-- A day is measured from midnight UTC until the next midnight, or until the newest row
-- the warehouse holds (a request or a fetch), so today's row covers the hours so far, and
-- a fetch job that stops shows as prices going stale rather than as missing days.
{% set fresh_hours = 6 %}
{% set milliseconds_per_hour = 3600000 %}
with fetches as (
    select * from {{ ref('stg_price_fetches') }}
),

newest_rows as (
    select max(fetched_at) as newest from fetches
    union all
    select max(updated_at) as newest from {{ ref('stg_requests') }}
),

measured as (
    select max(newest) as until from newest_rows
),

worked as (
    select
        price_group,
        fetched_at,
        lead(fetched_at) over (partition by price_group order by fetched_at) as next_worked_at
    from fetches
    where worked
),

fresh_spans as (
    select
        price_group,
        fetched_at as fresh_from,
        case
            when next_worked_at < {{ hours_after('fetched_at', fresh_hours) }} then next_worked_at
            else {{ hours_after('fetched_at', fresh_hours) }}
        end as fresh_until
    from worked
),

measured_days as (
    select
        cast(day as date) as day,
        {{ day_start('day') }} as day_start,
        least({{ hours_after(day_start('day'), 24) }}, m.until) as measured_until
    from {{ each_day(
        "(select min(cast(fetched_at as date)) from fetches)",
        "(select cast(until as date) from measured)"
    ) }}
    cross join measured as m
),

grid as (
    select d.day, d.day_start, d.measured_until, g.price_group
    from measured_days as d
    cross join (select distinct price_group from fetches) as g
),

fresh_time as (
    select
        g.day,
        g.price_group,
        sum({{ milliseconds_between(
            'greatest(s.fresh_from, g.day_start)', 'least(s.fresh_until, g.measured_until)'
        ) }}) as fresh_ms
    from grid as g
    inner join fresh_spans as s
        on s.price_group = g.price_group
        and s.fresh_from < g.measured_until
        and s.fresh_until > g.day_start
    group by g.day, g.price_group
),

tries as (
    select
        cast(fetched_at as date) as day,
        price_group,
        count(*) as fetches_tried,
        count(case when worked then 1 end) as fetches_worked,
        count(case when used_backup then 1 end) as fetches_on_backup
    from fetches
    group by cast(fetched_at as date), price_group
)

select
    g.day,
    g.price_group,
    coalesce(t.fetches_tried, 0) as fetches_tried,
    coalesce(t.fetches_worked, 0) as fetches_worked,
    coalesce(t.fetches_on_backup, 0) as fetches_on_backup,
    t.fetches_worked / t.fetches_tried as worked_share,
    t.fetches_on_backup / t.fetches_tried as backup_share,
    {{ milliseconds_between('g.day_start', 'g.measured_until') }}
        / {{ milliseconds_per_hour }} as hours_measured,
    coalesce(f.fresh_ms, 0)
        / nullif({{ milliseconds_between('g.day_start', 'g.measured_until') }}, 0) as fresh_share
from grid as g
left join tries as t on t.day = g.day and t.price_group = g.price_group
left join fresh_time as f on f.day = g.day and f.price_group = g.price_group
