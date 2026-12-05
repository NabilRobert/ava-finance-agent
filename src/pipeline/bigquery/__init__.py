"""The second warehouse target (ADR-001, D29): the same marts in BigQuery's sandbox.

Only synthetic data goes there (pipeline/synthetic_owners.py). The raw tables
are copied from the DuckDB warehouse with load jobs, dbt builds the marts with
its bigquery target, and `compare` checks both warehouses agree. Google's
libraries are an optional extra (`uv sync --extra bigquery`), so the Docker
images don't carry them.
"""
