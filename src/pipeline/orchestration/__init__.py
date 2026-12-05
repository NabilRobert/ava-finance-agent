"""Dagster runs the pipeline on a schedule (D7): the hourly and nightly jobs, retries, alerts.

- resources.py: the pipeline's settings and alerts as a Dagster resource, the retry policy.
- assets.py: the ingest, the dbt models, the hourly health checks, the nightly lake jobs.
- health.py: what the hourly check alerts on (a stale source, a failure-rate spike).
- definitions.py: the jobs, their schedules and the failed-run alert; `dagster dev` loads it.
"""
