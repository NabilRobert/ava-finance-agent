"""Exporting an owner's data (D38, rule 7, after the tracker's `tracker/ledger/export.py` on
main): every entry as CSV and every receipt as a file, in one ZIP; for a person, their
holdings, their history and their liquid answers too (src/ava/holdings/export.py), and the
connected Google Sheet, if any (src/ava/sheet/export.py), and what they paid for a plan
(src/ava/payments/export.py).

The receipts are opened with the owner's data key, as when they view one, and named by
the entry's date (no sent file name is kept, D18). A name that starts like a spreadsheet
formula gets a quote first, as in the tracker: names are typed by people. The ZIP is
built in a temporary file that spills to disk past a few megabytes, so a large export
doesn't sit in memory.
"""

import asyncio
import csv
import io
import tempfile
import zipfile
from collections import Counter
from datetime import datetime
from typing import IO, Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import attachments, ledger_entries
from ava.crypto import owner_data_key
from ava.entries.file_store import FileStore
from ava.entries.receipts import EXTENSIONS, DamagedFileError, open_damaged_or_not
from ava.entries.search import owned_by
from ava.holdings.export import holdings_files
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.payments.export import PAYMENTS_FILE, payments_file
from ava.people.account_export import ACCOUNT_FILE, account_file
from ava.sheet.export import SHEET_FILE, sheet_file
from ava.spreadsheet_text import safe_for_spreadsheets

# saved_at and edited_at are ISO 8601 with their UTC offset; empty for entries from before
# they were kept (migration 0024) and for entries never edited. time is HH:MM on the
# person's clock, empty for entries from before migration 0028.
HEADER: Final = (
    "date",
    "time",
    "saved_at",
    "edited_at",
    "direction",
    "category",
    "amount",
    "currency",
    "name",
    "entry_id",
)
ENTRIES_FILE: Final = "catatan.csv"
RECEIPTS_FOLDER: Final = "struk"
IN_MEMORY_BYTES: Final = 8 * 1024 * 1024  # past this the ZIP moves to a temporary file


def _iso(moment: datetime | None) -> str:
    return "" if moment is None else moment.isoformat(timespec="minutes")


async def entries_csv(connection: AsyncConnection, owner: Owner) -> str:
    rows = await connection.execute(
        select(
            ledger_entries.c.occurred_on,
            func.to_char(ledger_entries.c.occurred_time, "HH24:MI"),
            ledger_entries.c.saved_at,
            ledger_entries.c.edited_at,
            ledger_entries.c.direction,
            ledger_entries.c.category,
            ledger_entries.c.amount_minor,
            ledger_entries.c.currency,
            ledger_entries.c.transaction_name,
            ledger_entries.c.entry_id,
        )
        .where(owned_by(owner))
        .order_by(ledger_entries.c.occurred_on, ledger_entries.c.entry_id)
    )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(HEADER)
    for row in rows:
        day, clock, saved_at, edited_at, direction, category, amount, currency, name, entry_id = row
        writer.writerow(
            (
                day,
                clock or "",
                _iso(saved_at),
                _iso(edited_at),
                direction,
                category or "",
                amount,
                currency,
                safe_for_spreadsheets(name),
                entry_id,
            )
        )
    return output.getvalue()


async def _add_receipts(
    connection: AsyncConnection,
    owner: Owner,
    archive: zipfile.ZipFile,
    keys: tuple[bytes, FileStore],
) -> int:
    master_key, files = keys
    rows = await connection.execute(
        select(attachments.c.attachment_id, attachments.c.media_type, ledger_entries.c.occurred_on)
        .join(ledger_entries, ledger_entries.c.entry_id == attachments.c.entry_id)
        .where(attachments.c.owner_kind == owner.kind, attachments.c.owner_id == owner.owner_id)
        .order_by(ledger_entries.c.occurred_on, attachments.c.created_at)
    )
    data_key = await owner_data_key(connection, master_key, owner)
    per_day: Counter[str] = Counter()
    added = 0
    for attachment_id, media_type, day in rows.all():
        try:
            sealed = await asyncio.to_thread(files.read, attachment_id)
        except FileNotFoundError:
            continue  # a row whose file is gone: nothing to export, the CSV still lists the entry
        try:
            content = open_damaged_or_not(data_key, sealed, attachment_id)
        except DamagedFileError:
            continue  # a file that doesn't open: left out, like a missing one
        per_day[day.isoformat()] += 1
        name = f"{RECEIPTS_FOLDER}/struk-{day.isoformat()}-{per_day[day.isoformat()]}"
        # Stored, not deflated: the images are compressed already, and deflating them
        # again would only spend the event loop's time.
        extension = EXTENSIONS.get(media_type, "bin")
        archive.writestr(f"{name}.{extension}", content, compress_type=zipfile.ZIP_STORED)
        added += 1
    return added


async def build_export(
    connection: AsyncConnection, owner: Owner, master_key: bytes, files: FileStore
) -> IO[bytes]:
    """The owner's ZIP, rewound and ready to send; the caller closes it."""
    spool = tempfile.SpooledTemporaryFile(max_size=IN_MEMORY_BYTES)
    with zipfile.ZipFile(spool, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(ENTRIES_FILE, await entries_csv(connection, owner))
        if owner.kind == OwnerKind.USER:  # holdings are a person's, never a business's
            for name, text in (await holdings_files(connection, owner.owner_id)).items():
                archive.writestr(name, text)
            sheet = await sheet_file(connection, master_key, owner.owner_id)
            if sheet is not None:
                archive.writestr(SHEET_FILE, sheet)
            payments = await payments_file(connection, owner.owner_id)
            if payments is not None:
                archive.writestr(PAYMENTS_FILE, payments)
            account = await account_file(connection, owner.owner_id)
            if account is not None:
                archive.writestr(ACCOUNT_FILE, account)
        await _add_receipts(connection, owner, archive, (master_key, files))
    spool.seek(0)
    return spool
