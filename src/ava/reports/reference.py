"""A report's reference (D97): the short code both the admin and the person use to name one
report, such as "3F2A6C", shown as "#3F2A6C". Every report gets one when it is filed, kept
in its own unique column (`reports.reference`), so a person who quotes it in a chat can be
found in the inbox by it.

It is random, not part of the report's id: the id stays private to the inbox. The letters
leave out 0, O, 1 and I, so it reads out without mix-ups. 32**6 is about a billion codes;
a clash with an earlier report is skipped by the unique column and a new one is drawn.
"""

import secrets
import uuid
from dataclasses import dataclass

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.report_tables import REFERENCE_LENGTH, reports

REFERENCE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
MAX_DRAWS = 5  # a clash is one in millions at Yosan's size; five in a row means a fault


@dataclass(frozen=True)
class FiledReport:
    """A report just kept: its id for the inbox, its reference for people."""

    report_id: uuid.UUID
    reference: str


def new_reference() -> str:
    return "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(REFERENCE_LENGTH))


def typed_reference(typed: str) -> str:
    """A reference as someone typed it ("#3f2a6c", " 3F2A6C"), in the stored form."""
    return typed.strip().removeprefix("#").upper()


async def file_report(connection: AsyncConnection, row: dict[str, object]) -> FiledReport:
    """Inserts the report row (every column but the id and the reference) under a fresh
    reference, drawing again on a clash."""
    for _ in range(MAX_DRAWS):
        report_id = uuid.uuid4()
        reference = new_reference()
        kept = await connection.scalar(
            insert(reports)
            .values({**row, "report_id": report_id, "reference": reference})
            .on_conflict_do_nothing(index_elements=["reference"])
            .returning(reports.c.report_id)
        )
        if kept is not None:
            return FiledReport(report_id, reference)
    raise RuntimeError(
        f"No free report reference after {MAX_DRAWS} draws: check reports.reference's "
        "unique index and the random source."
    )
