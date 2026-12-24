"""The one `ava-bot tell-terms` run allowed at a time (D106, migration 0067).

A run holds a row here while it sends. It is not a person's data: it names no one, so it
has no row security, and it is gone once the run ends. Kept apart from tables.py, which is
already at its size limit.
"""

from sqlalchemy import Column, DateTime, Table, Uuid

from ava.database.schema import metadata

terms_notice_runs = Table(
    "terms_notice_runs",
    metadata,
    Column("run_id", Uuid, primary_key=True),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("seen_at", DateTime(timezone=True), nullable=False),  # its last page asked for
)
