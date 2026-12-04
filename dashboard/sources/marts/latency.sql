-- Grain and meaning: transform/models/marts/mart_latency.sql
-- Evidence charts a plain timestamp, not one with a time zone: hours are shown in UTC.
select timezone('UTC', hour) as hour, kind, requests, p50_ms, p95_ms
from mart_latency
