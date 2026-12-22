"""The entries tool can list the biggest entries first: "my three biggest expenses" in a
month of more entries than it shows must still find them (src/ava/entries/search.py)."""

import uuid
from datetime import date, timedelta

from ava.entries.search import MAX_ENTRY_ROWS, EntryQuery, find_entries
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from tests.conftest import Databases
from world.ledgers import Entry, Ledger
from world.seed import seed

MONTH_START = date(2026, 9, 1)
BIGGEST_AMOUNT = 9_000_000
SMALL_AMOUNT = 20_000


async def _a_busy_month_with_the_biggest_first_of_all(databases: Databases) -> Owner:
    """More entries than the tool shows, and the biggest one is the oldest."""
    user_id = uuid.uuid4()
    entries = [Entry(uuid.uuid4(), "Rent", BIGGEST_AMOUNT, "IDR", MONTH_START)]
    for index in range(MAX_ENTRY_ROWS + 10):
        day = MONTH_START + timedelta(days=1 + index % 28)
        entries.append(Entry(uuid.uuid4(), "Coffee", SMALL_AMOUNT + index, "IDR", day))
    await seed(databases.app, [Ledger(user_id, None, tuple(entries))])
    return Owner(kind=OwnerKind.USER, owner_id=user_id)


async def test_the_biggest_entry_of_a_busy_month_is_listed_first_when_asked(
    databases: Databases,
) -> None:
    owner = await _a_busy_month_with_the_biggest_first_of_all(databases)
    september = EntryQuery(MONTH_START, date(2026, 9, 30), biggest_first=True)
    async with databases.owner.connect() as connection:
        found = await find_entries(connection, owner, september)

    amounts = [int(str(row["amount_minor"])) for row in found.rows]
    assert amounts[0] == BIGGEST_AMOUNT
    assert amounts == sorted(amounts, reverse=True)


async def test_entries_are_still_newest_first_unless_asked(databases: Databases) -> None:
    owner = await _a_busy_month_with_the_biggest_first_of_all(databases)
    async with databases.owner.connect() as connection:
        found = await find_entries(connection, owner, EntryQuery(MONTH_START, date(2026, 9, 30)))

    days = [str(row["occurred_on"]) for row in found.rows]  # ISO dates sort as text
    assert days == sorted(days, reverse=True)
    assert BIGGEST_AMOUNT not in [row["amount_minor"] for row in found.rows]


async def test_a_big_yen_entry_is_listed_among_the_biggest_beside_many_rupiah_ones(
    databases: Databases,
) -> None:
    """Rupiah and yen are both stored in whole units, so ¥30.000 (about Rp3.000.000) is a
    smaller number than a Rp100.000 coffee. Each currency's biggest must still be shown."""
    user_id = uuid.uuid4()
    entries = [Entry(uuid.uuid4(), "Hotel Kyoto", 30_000, "JPY", MONTH_START)]
    for index in range(MAX_ENTRY_ROWS + 10):
        day = MONTH_START + timedelta(days=1 + index % 28)
        entries.append(Entry(uuid.uuid4(), "Coffee", 100_000 + index, "IDR", day))
    await seed(databases.app, [Ledger(user_id, None, tuple(entries))])
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)

    september = EntryQuery(MONTH_START, date(2026, 9, 30), biggest_first=True)
    async with databases.owner.connect() as connection:
        found = await find_entries(connection, owner, september)

    assert "Hotel Kyoto" in [row["transaction_name"] for row in found.rows]
