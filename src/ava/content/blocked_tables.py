"""The blocked list's table (D91, migration 0052): keyed fingerprints of the chat identifiers
and email (bug 86, migration 0058) of blocked people the purge deleted. No name, no Yosan
id: nothing leads back to the person, so it sits outside row-level security. The owner's
login writes it; Ava's login only reads it and deletes what the admin removes.

The free-month list (D160, migration 0097) is kept the same way, with its own key: the
identifiers of accounts deleted after their free month had begun. Ava's login only reads it."""

from sqlalchemy import CheckConstraint, Column, Date, String, Table

from ava.database.schema import metadata

blocked_fingerprints = Table(
    "blocked_fingerprints",
    metadata,
    Column("fingerprint", String(64), primary_key=True),
    Column("identifier_kind", String(16), nullable=False),
    Column("listed_on", Date, nullable=False),
    CheckConstraint(
        "identifier_kind IN ('telegram', 'whatsapp', 'phone', 'email')", name="identifier_kind"
    ),
)


free_month_fingerprints = Table(
    "free_month_fingerprints",
    metadata,
    Column("fingerprint", String(64), primary_key=True),
    Column("identifier_kind", String(16), nullable=False),
    Column("listed_on", Date, nullable=False),
    CheckConstraint(
        "identifier_kind IN ('telegram', 'whatsapp', 'phone', 'email')",
        name="free_month_identifier_kind",
    ),
)
