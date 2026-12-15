{#
  SQL that DuckDB and BigQuery spell differently (ADR-001: one dbt project,
  two targets). Each macro dispatches on the target's adapter: `default__`
  is DuckDB's spelling, `bigquery__` is BigQuery's. The models call these
  and stay the same on both targets.

  dbt's own cross-database macros are used where they agree (date_trunc,
  bool_or). Its dateadd and datediff aren't: on BigQuery they cast to
  DATETIME, which BigQuery refuses to compare with a TIMESTAMP.
#}

{# Ava's ids are UUIDs; BigQuery has no UUID type, so they stay strings there. #}
{% macro id_type() %}{{ return(adapter.dispatch('id_type')()) }}{% endmacro %}
{% macro default__id_type() %}uuid{% endmacro %}
{% macro bigquery__id_type() %}string{% endmacro %}

{% macro milliseconds_between(start_column, end_column) %}
    {{- return(adapter.dispatch('milliseconds_between')(start_column, end_column)) -}}
{% endmacro %}
{% macro default__milliseconds_between(start_column, end_column) -%}
    date_diff('millisecond', {{ start_column }}, {{ end_column }})
{%- endmacro %}
{% macro bigquery__milliseconds_between(start_column, end_column) -%}
    timestamp_diff({{ end_column }}, {{ start_column }}, millisecond)
{%- endmacro %}

{% macro days_before(timestamp_column, days) %}
    {{- return(adapter.dispatch('days_before')(timestamp_column, days)) -}}
{% endmacro %}
{% macro default__days_before(timestamp_column, days) -%}
    {{ timestamp_column }} - interval {{ days }} day
{%- endmacro %}
{% macro bigquery__days_before(timestamp_column, days) -%}
    timestamp_sub({{ timestamp_column }}, interval {{ days }} day)
{%- endmacro %}

{# An aggregate: `value` from the latest row (by `order_column`) where `condition` holds. #}
{% macro latest_value_where(value, order_column, condition) %}
    {{- return(adapter.dispatch('latest_value_where')(value, order_column, condition)) -}}
{% endmacro %}
{#
  A latest row whose value is null (a failed step without an error type) must give null,
  not the value of an older row. DuckDB's arg_max skips null values, so arg_max_null;
  on BigQuery, wrapping the value in a struct keeps it from being skipped by IGNORE
  NULLS. Only rows outside the condition are skipped (tests: models/unit_tests.yml).
#}
{% macro default__latest_value_where(value, order_column, condition) -%}
    arg_max_null({{ value }}, {{ order_column }}) filter (where {{ condition }})
{%- endmacro %}
{% macro bigquery__latest_value_where(value, order_column, condition) -%}
    array_agg(
        if({{ condition }}, struct({{ value }} as value), null)
        ignore nulls order by {{ order_column }} desc limit 1
    )[safe_offset(0)].value
{%- endmacro %}

{#
  An exact percentile over a window, with linear interpolation on both
  targets. A window, not an aggregate, because BigQuery's exact
  percentile_cont exists only as a window function.
#}
{% macro percentile_over(column, fraction, partition_columns) %}
    {{- return(adapter.dispatch('percentile_over')(column, fraction, partition_columns)) -}}
{% endmacro %}
{% macro default__percentile_over(column, fraction, partition_columns) -%}
    quantile_cont({{ column }}, {{ fraction }}) over (partition by {{ partition_columns }})
{%- endmacro %}
{% macro bigquery__percentile_over(column, fraction, partition_columns) -%}
    percentile_cont({{ column }}, {{ fraction }}) over (partition by {{ partition_columns }})
{%- endmacro %}

{#
  The aggregate median, for a warning check only: BigQuery's is approximate
  (approx_quantiles), which is fine for "is this hour unusual?".
#}
{% macro median_of(column) %}{{ return(adapter.dispatch('median_of')(column)) }}{% endmacro %}
{% macro default__median_of(column) %}median({{ column }}){% endmacro %}
{% macro bigquery__median_of(column) %}approx_quantiles({{ column }}, 2)[offset(1)]{% endmacro %}

{# SHA-256 as lowercase hex on both: DuckDB returns hex already, BigQuery returns bytes. #}
{% macro sha256_hex(text) %}{{ return(adapter.dispatch('sha256_hex')(text)) }}{% endmacro %}
{% macro default__sha256_hex(text) %}sha256({{ text }}){% endmacro %}
{% macro bigquery__sha256_hex(text) %}to_hex(sha256({{ text }})){% endmacro %}

{# A FROM item: one row per day from `first_day` to `last_day`, both included, as `day`. #}
{% macro each_day(first_day, last_day) %}
    {{- return(adapter.dispatch('each_day')(first_day, last_day)) -}}
{% endmacro %}
{% macro default__each_day(first_day, last_day) -%}
    range({{ first_day }}, {{ last_day }} + interval 1 day, interval 1 day) as days(day)
{%- endmacro %}
{% macro bigquery__each_day(first_day, last_day) -%}
    unnest(generate_date_array({{ first_day }}, {{ last_day }})) as day
{%- endmacro %}

{# 0 is Sunday on both: BigQuery counts from 1. #}
{% macro day_of_week(day) %}{{ return(adapter.dispatch('day_of_week')(day)) }}{% endmacro %}
{% macro default__day_of_week(day) %}dayofweek({{ day }}){% endmacro %}
{% macro bigquery__day_of_week(day) %}extract(dayofweek from {{ day }}) - 1{% endmacro %}

{% macro month_name(day) %}{{ return(adapter.dispatch('month_name')(day)) }}{% endmacro %}
{% macro default__month_name(day) %}monthname({{ day }}){% endmacro %}
{% macro bigquery__month_name(day) %}format_date('%B', {{ day }}){% endmacro %}

{% macro hours_after(timestamp_column, hours) %}
    {{- return(adapter.dispatch('hours_after')(timestamp_column, hours)) -}}
{% endmacro %}
{% macro default__hours_after(timestamp_column, hours) -%}
    ({{ timestamp_column }} + interval {{ hours }} hour)
{%- endmacro %}
{% macro bigquery__hours_after(timestamp_column, hours) -%}
    timestamp_add({{ timestamp_column }}, interval {{ hours }} hour)
{%- endmacro %}

{# Midnight UTC at the start of a day, as a timestamp (the warehouse runs in UTC). #}
{% macro day_start(day) %}{{ return(adapter.dispatch('day_start')(day)) }}{% endmacro %}
{% macro default__day_start(day) %}cast(cast({{ day }} as date) as timestamptz){% endmacro %}
{% macro bigquery__day_start(day) %}timestamp(cast({{ day }} as date)){% endmacro %}
