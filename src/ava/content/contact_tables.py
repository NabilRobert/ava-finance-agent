"""The number the operator may reach a payer on (D153, migration 0087): one per person, typed
or confirmed by them. Only the person and the admin's Pembayaran list read it. The number
WhatsApp gives is another one (whatsapp_tables.py), and is never copied here by itself."""

from typing import Final

from sqlalchemy import Column, DateTime, ForeignKey, String, Table, Uuid

from ava.database.schema import metadata

NUMBER_CHARS: Final = 16  # "+" and the 15 digits E.164 allows

contact_numbers = Table(
    "contact_numbers",
    metadata,
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
    Column("number", String(NUMBER_CHARS), nullable=False),
    Column("saved_at", DateTime(timezone=True), nullable=False),
)
