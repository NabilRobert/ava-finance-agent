"""People's own categories (D60, migration 0034), beside the built-in list (D31).

One row per custom category of a person or a business: its tidied name (each word
capitalised, src/ava/entries/custom_categories.py), whether it's for spending or income, and its
colour and icon from the set the web draws with. Owned like entries: row-level security
keeps a person's or business's rows to them, and deleting the owner deletes them
(src/ava/deletion/owners.py). Entries keep the category as its name, as they do for built-ins.
"""

from sqlalchemy import Column, DateTime, Enum, Index, String, Table, Uuid, func

from ava.content.tables import owner_kind_column
from ava.database.schema import metadata, stored_values
from ava.metadata.vocabulary import EntryDirection

MAX_CATEGORY_NAME_CHARS = 40  # the entries' category column's size

custom_categories = Table(
    "custom_categories",
    metadata,
    Column("category_id", Uuid, primary_key=True),
    Column("owner_kind", owner_kind_column(), nullable=False),
    Column("owner_id", Uuid, nullable=False),
    Column("name", String(MAX_CATEGORY_NAME_CHARS), nullable=False),
    Column(
        "direction",
        Enum(
            EntryDirection,
            name="custom_category_direction",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=stored_values,
        ),
        nullable=False,
    ),
    Column("colour", String(20), nullable=False),
    Column("icon", String(30), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# One name per owner whatever its case, so "kopi" can't sit beside "Kopi".
Index(
    "custom_categories_name",
    custom_categories.c.owner_kind,
    custom_categories.c.owner_id,
    func.lower(custom_categories.c.name),
    unique=True,
)
