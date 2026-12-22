"""The one SQLAlchemy MetaData every Ava table registers on, so Alembic sees them all.

Two kinds of table share it, and the database keeps them apart (phase 4,
section 1): metadata tables (src/ava/metadata/tables.py), which the pipeline
may read, and content tables (src/ava/content/tables.py), which never leave Ava.
"""

from enum import StrEnum

from sqlalchemy import MetaData

metadata = MetaData()


def stored_values(enum_class: type[StrEnum]) -> list[str]:
    """Store the lower-case values ("ask"), not the member names ("ASK")."""
    return [member.value for member in enum_class]
