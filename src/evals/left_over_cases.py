"""The offline suite's "what is left" cases (D122, bug 144): "sisa bulan ini", "how much do
I have left", "残りはいくら". Before these, no case asked it, and the model subtracted the
totals itself, wrongly.

Their entries are a month of their own, December 2026, seeded here: the ledgers in
src/world/ledgers.py hold only spending in September to November, and income in those
months would change what the other cases mean. Four of the suite's people get a month each:
- more in than out: asked in English, Indonesian and Japanese, and as a follow-up;
- more out than in: the answer says so, with the figure below zero;
- no income at all: the answer says none is noted and gives the spending, never a minus;
- rupiah and yen both: a figure for each, never added together.
One more asks what is left of a debt ("sisa utangku"), which stays a holdings question: the
right figure is what the first person who owes something owes.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import date

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.content.tables import ledger_entries
from ava.database.owner_scope import owner_for, scope_to
from ava.metadata.vocabulary import EntryDirection
from evals.asset_cases import worth_now_and_then
from evals.cases import Case

LEFT_OVER_KIND = "left_over"
MONTH = date(2026, 12, 1)
# The seeded ids are worked out from this, so seeding twice adds nothing.
ID_SPACE = uuid.UUID("7d1c2e9a-4b3f-4c6d-9e8a-122000000000")


@dataclass(frozen=True)
class MadeUpEntry:
    name: str
    amount_minor: int
    currency: str = "IDR"
    direction: EntryDirection = EntryDirection.SPENDING


# One made-up December per person, in the order of the people the suite passes in.
MORE_IN = (
    MadeUpEntry("Gaji", 9_000_000, direction=EntryDirection.INCOME),
    MadeUpEntry("Sewa kos", 2_750_000),
    MadeUpEntry("Belanja bulanan", 1_250_000),
)
MORE_OUT = (
    MadeUpEntry("Honor", 3_000_000, direction=EntryDirection.INCOME),
    MadeUpEntry("Servis motor", 3_400_000),
    MadeUpEntry("Makan", 600_000),
)
NO_INCOME = (MadeUpEntry("Bensin", 450_000), MadeUpEntry("Pulsa", 300_000))
TWO_CURRENCIES = (
    MadeUpEntry("Gaji", 7_000_000, direction=EntryDirection.INCOME),
    MadeUpEntry("Listrik", 2_000_000),
    MadeUpEntry("Arubaito", 50_000, "JPY", EntryDirection.INCOME),
    MadeUpEntry("Densha", 12_000, "JPY"),
)
MONTHS_SEEDED = (MORE_IN, MORE_OUT, NO_INCOME, TWO_CURRENCIES)


def _left(entries: tuple[MadeUpEntry, ...], currency: str = "IDR") -> int:
    signed = [
        entry.amount_minor if entry.direction == EntryDirection.INCOME else -entry.amount_minor
        for entry in entries
        if entry.currency == currency
    ]
    return sum(signed)


async def seed_left_over_months(engine: AsyncEngine, user_ids: list[uuid.UUID]) -> None:
    """Each person's made-up December, one per entry of MONTHS_SEEDED."""
    async with engine.begin() as connection:
        for user_id, entries in zip(user_ids, MONTHS_SEEDED, strict=False):
            await scope_to(connection, owner_for(user_id, None))  # row-level security (D38)
            rows = [
                {
                    "entry_id": uuid.uuid5(ID_SPACE, f"{user_id}:{index}"),
                    "user_id": user_id,
                    "transaction_name": entry.name,
                    "amount_minor": entry.amount_minor,
                    "currency": entry.currency,
                    "occurred_on": MONTH.replace(day=3 + index),
                    "direction": entry.direction,
                }
                for index, entry in enumerate(entries)
            ]
            await connection.execute(insert(ledger_entries).on_conflict_do_nothing(), rows)


def _case(case_id: str, user_id: uuid.UUID, question: str, *figures: int) -> Case:
    return Case(f"left-{case_id}", LEFT_OVER_KIND, user_id, None, question, figures)


async def _debt_case(engine: AsyncEngine, user_ids: list[uuid.UUID]) -> list[Case]:
    """ "Sisa utangku" for the first person who owes something; none if no one does."""
    for user_id in user_ids:
        now, _ = await worth_now_and_then(engine, user_id)
        if now.owed > 0:
            return [_case("debt-id", user_id, "Berapa sisa utangku?", now.owed)]
    return []


async def left_over_cases(engine: AsyncEngine, user_ids: list[uuid.UUID]) -> list[Case]:
    """Eight cases, once seed_left_over_months has given the first four people a December
    and the suite has given everyone holdings."""
    more_in, more_out, no_income, two = user_ids[:4]
    left = _left(MORE_IN)
    follow_up = _case("follow-up-id", more_in, "Terus sisanya berapa?", left)
    return [
        _case("en", more_in, "How much do I have left in December 2026?", left),
        _case("id", more_in, "Berapa sisa uangku bulan Desember 2026?", left),
        _case("ja", more_in, "2026年12月の残りはいくらですか？", left),
        replace(follow_up, earlier_question="Pemasukanku Desember 2026 berapa?"),
        _case("below-zero-id", more_out, "Sisa bulan Desember 2026 berapa?", _left(MORE_OUT)),
        Case(
            "left-no-income-en",
            LEFT_OVER_KIND,
            no_income,
            None,
            "How much money is left over from December 2026?",
            (-_left(NO_INCOME),),  # the spending: there is no income to take it from
            forbids_negative_figures=True,
        ),
        _case(
            "two-currencies-en",
            two,
            "How much do I have left in December 2026?",
            _left(TWO_CURRENCIES),
            _left(TWO_CURRENCIES, "JPY"),
        ),
        *await _debt_case(engine, user_ids),
    ]
