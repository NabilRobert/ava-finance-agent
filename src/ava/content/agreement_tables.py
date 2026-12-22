"""Who accepted which version of Ava's agreement, when, and where (D35, migration 0018).

Content only: the pipeline never sees it. A row goes when its user does (the
foreign key cascades), so deleting a person deletes their acceptances too.
Kept apart from tables.py, which is already at its size limit.
"""

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    PrimaryKeyConstraint,
    Table,
    Uuid,
)

from ava.database.schema import metadata, stored_values
from ava.metadata.vocabulary import AgreementChannel

agreement_acceptances = Table(
    "agreement_acceptances",
    metadata,
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column("version", Integer, nullable=False),
    Column(
        "channel",
        Enum(
            AgreementChannel,
            name="agreement_channel",
            native_enum=False,
            create_constraint=True,
            length=10,
            values_callable=stored_values,
        ),
        nullable=False,
    ),
    Column("accepted_at", DateTime(timezone=True), nullable=False),
    PrimaryKeyConstraint("user_id", "version"),
)
