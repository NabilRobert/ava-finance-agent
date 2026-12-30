"""The admin fixing someone's saved entry from Proses Yosan (D33 addendum, agreement v4).

Whose entry it is comes from the request's metadata row, never from the browser. The
owner then passes the same gates as for their own edit (approved, and on the newest
agreement, v4, which tells them about fixes), and the change goes through change_entry,
as theirs would. Only the fields Yosan reads from a message can change; nothing is
deleted. Each fix keeps who, when, and every changed field before and after
(content/fix_tables.py), and the caller learns whom to tell about it on Telegram. A
personal fix for someone whose only chat is WhatsApp is marked to go with their next reply
instead (whatsapp/notices.py, D89).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.ledger_models import EntryFixedResponse, EntryResponse, FieldChangeResponse
from ava.content.fix_tables import entry_fixes
from ava.content.tables import users
from ava.entries.changes import EntryChanges, EntryProblemError, change_entry, saved_entry
from ava.ids import uuid7
from ava.metadata.tables import requests
from ava.offered_languages import handed_out_language
from ava.request.gates import Admission, check_people
from ava.request.owners import owner_of
from ava.whatsapp.notices import is_whatsapp_only

# A fixable field's value as the entry holds it: a name, an amount, a category, a day or a
# time ("19:30"); None for an empty category or time.
type FixableValue = str | int | date | None


@dataclass(frozen=True)
class EntryFix:
    admin_id: uuid.UUID
    request_id: uuid.UUID  # the story on Proses Yosan: it says whose entry this is
    entry_id: uuid.UUID
    changes: EntryChanges


def _fixable_fields(entry: EntryResponse) -> dict[str, FixableValue]:
    """The fields a fix may change, by name: only the ones Yosan reads from a message."""
    return {
        "transaction_name": entry.transaction_name,
        "amount_minor": entry.amount_minor,
        "category": entry.category,
        "occurred_on": entry.occurred_on,
        "occurred_time": entry.occurred_time,
    }


def changed_fields(before: EntryResponse, after: EntryResponse) -> dict[str, FieldChangeResponse]:
    """Each fixable field that differs: {"category": {"before": "Makan", "after": ...}}."""
    old_values, new_values = _fixable_fields(before), _fixable_fields(after)
    changed: dict[str, FieldChangeResponse] = {}
    for field, old in old_values.items():
        new = new_values[field]
        if str(old) != str(new):
            changed[field] = FieldChangeResponse(before=_json_ready(old), after=_json_ready(new))
    return changed


def _json_ready(value: FixableValue) -> str | int | None:
    """JSON-ready: amounts stay numbers, dates become text."""
    return value if value is None or isinstance(value, int | str) else str(value)


async def _admission_for(connection: AsyncConnection, request_id: uuid.UUID) -> Admission:
    row = (
        await connection.execute(
            select(requests.c.user_id, requests.c.business_id).where(
                requests.c.request_id == request_id
            )
        )
    ).first()
    if row is None or row.user_id is None:
        raise EntryProblemError("entry_not_found")
    return Admission(None, None, row.user_id, row.business_id)


async def _record_fix(
    connection: AsyncConnection,
    fix: EntryFix,
    admission: Admission,
    changed: dict[str, FieldChangeResponse],
) -> None:
    is_personal = admission.business_id is None
    whatsapp_due = is_personal and await is_whatsapp_only(connection, admission.user_id)
    await connection.execute(
        insert(entry_fixes).values(
            fix_id=uuid7(),
            entry_id=fix.entry_id,
            user_id=admission.user_id,
            business_id=admission.business_id,
            admin_id=fix.admin_id,
            fixed_at=datetime.now(UTC),
            changes={field: change.model_dump() for field, change in changed.items()},
            whatsapp_due=whatsapp_due,
        )
    )


async def fix_entry(connection: AsyncConnection, fix: EntryFix) -> EntryFixedResponse:
    """Applies the fix and records it; returns the entry, what changed, and whom to tell.

    Raises RefusedError when the owner may not be served (left, or not on v4 yet), and
    EntryProblemError when the entry isn't theirs or the change doesn't fit.
    """
    admission = await _admission_for(connection, fix.request_id)
    # The operator correcting an entry is a correction: a Freeze doesn't stop it (D102).
    # A correction is open while frozen for not paying too (D160), so it needs no start date.
    await check_people(connection, admission, "correct", starts_on=None)  # also scopes RLS
    owner = owner_of(admission)
    before = await saved_entry(connection, owner, fix.entry_id)
    if before is None:
        raise EntryProblemError("entry_not_found")
    after = await change_entry(connection, owner, fix.entry_id, fix.changes)
    changed = changed_fields(before, after)
    if changed:
        await _record_fix(connection, fix, admission, changed)
    person = (
        await connection.execute(
            select(users.c.telegram_user_id, handed_out_language()).where(
                users.c.user_id == admission.user_id
            )
        )
    ).one()
    return EntryFixedResponse(
        entry=after,
        changes=changed,
        owner_user_id=admission.user_id,
        telegram_user_id=person.telegram_user_id,
        language=person.language,
    )
