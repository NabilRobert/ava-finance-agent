"""The entries tool: an owner's entries, filtered, with totals worked out in SQL (A5, A9).

The model never writes SQL and never chooses whose entries it sees: the owner
comes from the request, and every query is filtered by it. Totals are sums in
the database, because a model adding numbers gets sums wrong.
"""

import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import attachments, ledger_entries
from ava.entries.left_over import LeftOver, left_over_of
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, OwnerKind
from ava.parsing.keywords import DEFAULT_SPENDING_CATEGORY

MAX_ENTRY_ROWS = 50  # enough to answer; more would flood the prompt
# What a listed entry shows, for the model's tool and the web's list alike.
ENTRY_COLUMNS = (
    ledger_entries.c.entry_id,
    ledger_entries.c.transaction_name,
    ledger_entries.c.amount_minor,
    ledger_entries.c.currency,
    ledger_entries.c.occurred_on,
    # "19:30" as text, the way every caller shows it; empty on entries from before 0028.
    func.to_char(ledger_entries.c.occurred_time, "HH24:MI").label("occurred_time"),
    ledger_entries.c.direction,
    ledger_entries.c.category,
    ledger_entries.c.saved_at,
    ledger_entries.c.edited_at,
)
# Shown to people, not needed by the model: left out of its tool results to save tokens.
PEOPLE_ONLY_COLUMNS = ("saved_at", "edited_at")
# An entry with no category is shown under Lainnya (the web's entry lists do the same), so
# it is found and summed under that name too.
FILED_UNDER = func.coalesce(ledger_entries.c.category, DEFAULT_SPENDING_CATEGORY)

# Minor units per direction, then per currency: {"spending": {"IDR": 350000}}.
type DirectionTotals = dict[str, dict[str, int]]
# The same, split per category, biggest first: {"spending": {"IDR": {"Tagihan": 791000}}}.
type CategoryTotals = dict[str, dict[str, dict[str, int]]]


@dataclass(frozen=True)
class EntryQuery:
    date_from: date | None = None
    date_to: date | None = None
    name_contains: str | None = None
    # Any of these as whole words of the name, in any case ("tol" finds "Tol Cipularang",
    # not "Tolak Angin", bug 210): a recipe's names (ask/recipes, D155).
    names: tuple[str, ...] = ()
    # Endings that leave a name's word the same ("nya": "Kopinya"): the caller's list.
    name_endings: tuple[str, ...] = ()
    # True: at the start of a word instead ("grab" also finds "GrabFood"). Only to see
    # whether whole words left an entry out, so the recipe isn't sure (ask/recipes/answer.py).
    names_match_word_starts: bool = False
    # One category's entries, built-in or the owner's own (D60), named in any case: "makan".
    category: str | None = None
    direction: EntryDirection | None = None
    # For "my biggest expenses": newest first, a month of more than MAX_ENTRY_ROWS entries
    # could leave its biggest out of what the model is shown.
    biggest_first: bool = False

    @property
    def is_narrowed(self) -> bool:
        """Whether a name, category or direction narrows it, as _filters reads them (an
        empty name or category narrows nothing): then no left-over is worked out."""
        has_name = bool(self.name_contains) or any(self.names)
        return has_name or bool(self.category) or self.direction is not None


@dataclass(frozen=True)
class CategorySum:
    """Every matching entry of one category, direction and currency, added up in SQL.
    Entries with no category are added up under Lainnya, as the pages show them."""

    category: str
    direction: str
    currency: str
    total_minor: int
    entry_count: int


@dataclass(frozen=True)
class EntrySearch:
    rows: list[dict[str, object]]
    # Over every matching entry, not only the rows shown.
    totals: DirectionTotals = field(default_factory=dict[str, dict[str, int]])
    category_totals: CategoryTotals = field(default_factory=dict[str, dict[str, dict[str, int]]])
    # How many entries the totals cover: the rows shown are at most MAX_ENTRY_ROWS of them.
    entry_count: int = 0
    is_truncated: bool = False
    # Income less spending per currency (entries/left_over.py); None when the search was
    # narrowed by a name or category, where a left-over would mislead (D122).
    left_over: LeftOver | None = None

    @property
    def currencies(self) -> frozenset[str]:
        """The currencies of every entry found. Amounts in two of them can't be ranked against
        each other: ¥900 is a smaller number than Rp250.000, not less money (bug 212)."""
        found: set[str] = set()
        for per_currency in self.totals.values():
            found.update(per_currency)
        return frozenset(found)

    def as_tool_result(self) -> dict[str, object]:
        """What the model sees, in-process or over MCP: ids as strings, dates as ISO."""
        result: dict[str, object] = {
            "entries": [_for_the_model(row) for row in self.rows],
            "totals_minor_units": self.totals,
            "category_totals_minor_units": self.category_totals,
            "entry_count": self.entry_count,
            "is_truncated": self.is_truncated,
        }
        if self.left_over is not None:
            result["left_over"] = self.left_over
        return result


def _for_the_model(row: dict[str, object]) -> dict[str, object]:
    kept = {name: value for name, value in row.items() if name not in PEOPLE_ONLY_COLUMNS}
    return {**kept, "entry_id": str(row["entry_id"])}


def owned_by(owner: Owner) -> ColumnElement[bool]:
    if owner.kind == OwnerKind.BUSINESS:
        return ledger_entries.c.business_id == owner.owner_id
    return ledger_entries.c.user_id == owner.owner_id


def _filters(owner: Owner, query: EntryQuery) -> list[ColumnElement[bool]]:
    conditions = [owned_by(owner)]
    if query.date_from is not None:
        conditions.append(ledger_entries.c.occurred_on >= query.date_from)
    if query.date_to is not None:
        conditions.append(ledger_entries.c.occurred_on <= query.date_to)
    if query.name_contains:
        conditions.append(
            ledger_entries.c.transaction_name.icontains(query.name_contains, autoescape=True)
        )
    if any(query.names):
        conditions.append(_any_name(query))
    if query.category:
        conditions.append(func.lower(FILED_UNDER) == query.category.strip().lower())
    if query.direction is not None:
        conditions.append(ledger_entries.c.direction == query.direction)
    return conditions


def _name_pattern(word: str, endings: Sequence[str], is_whole_word: bool) -> str:
    r"""A Postgres pattern for `word` as whole words: "\mtol\M" finds "Tol Cipularang", never
    "Tolak Angin" (bug 210), with one of the endings allowed ("\mkopi(?:nya|ku)?\M" finds
    "Kopinya"); or at the start of a word, "\mtol". Every mark in the word is escaped, so
    "c++" or "50%" match as written, never as pattern signs; a word ending in a mark gets no
    end of word, which a mark never has."""
    escaped = "".join(c if c.isalnum() or c == " " else f"\\{c}" for c in word)
    if not is_whole_word or not word[-1:].isalnum():
        return f"\\m{escaped}"
    if not endings:
        return f"\\m{escaped}\\M"
    either = "|".join(re.escape(ending) for ending in endings)
    return f"\\m{escaped}(?:{either})?\\M"


def _any_name(query: EntryQuery) -> ColumnElement[bool]:
    """A name holding any of the query's words, as whole words or word starts, any case."""
    name = ledger_entries.c.transaction_name
    is_whole_word = not query.names_match_word_starts
    endings = query.name_endings
    patterns = (_name_pattern(word, endings, is_whole_word) for word in query.names if word)
    return or_(*(name.regexp_match(pattern, flags="i") for pattern in patterns))


def _order_of(query: EntryQuery) -> list[ColumnElement[object]]:
    # Latest in the day first; the id breaks ties, so a changed row keeps its place.
    newest_first: list[ColumnElement[object]] = [
        ledger_entries.c.occurred_on.desc(),
        ledger_entries.c.occurred_time.desc().nulls_last(),
        ledger_entries.c.entry_id,
    ]
    if not query.biggest_first:
        return newest_first
    # Rupiah and yen are both whole units, so ¥30.000 is a smaller number than Rp100.000
    # though worth far more. Ranking within each currency and taking the ranks in turn
    # shows every currency's biggest; the model compares them across currencies.
    rank_in_currency = func.row_number().over(
        partition_by=ledger_entries.c.currency,
        order_by=[ledger_entries.c.amount_minor.desc(), *newest_first],
    )
    return [rank_in_currency, ledger_entries.c.amount_minor.desc(), *newest_first]


async def find_entries(
    connection: AsyncConnection, owner: Owner, query: EntryQuery, limit: int = MAX_ENTRY_ROWS
) -> EntrySearch:
    """The newest `limit` matching entries (or the biggest, if asked), and totals over all."""
    conditions = _filters(owner, query)
    listing = select(*ENTRY_COLUMNS).where(*conditions).order_by(*_order_of(query))
    rows = (await connection.execute(listing.limit(limit + 1))).mappings().all()
    sums = await sum_per_category(connection, conditions)
    totals = direction_totals(sums)
    return EntrySearch(
        rows=[dict(row) for row in rows[:limit]],
        totals=totals,
        category_totals=category_totals_of(sums),
        entry_count=sum(each.entry_count for each in sums),
        is_truncated=len(rows) > limit,
        left_over=None if query.is_narrowed else left_over_of(totals),
    )


async def sum_per_category(
    connection: AsyncConnection, conditions: Sequence[ColumnElement[bool]]
) -> list[CategorySum]:
    """The matching entries added up per category, direction and currency, biggest first:
    the one query behind Ask's totals and Wawasan's categories (entries/totals.py)."""
    # Grouped by FILED_UNDER, so entries with no category join Lainnya before the sort: merged
    # afterwards, Lainnya 300 + none 300 sat below Makan 500 though it is the biggest.
    filed_under = FILED_UNDER.label("filed_under")
    total = func.sum(ledger_entries.c.amount_minor)
    result = await connection.execute(
        select(
            filed_under, ledger_entries.c.direction, ledger_entries.c.currency, total, func.count()
        )
        .where(*conditions)
        .group_by(filed_under, ledger_entries.c.direction, ledger_entries.c.currency)
        .order_by(total.desc(), filed_under)
    )
    return [
        CategorySum(category, str(direction), currency, int(amount), int(count))
        for category, direction, currency, amount, count in result.all()
    ]


def direction_totals(sums: Sequence[CategorySum]) -> DirectionTotals:
    totals: DirectionTotals = {}
    for each in sums:
        per_currency = totals.setdefault(each.direction, {})
        per_currency[each.currency] = per_currency.get(each.currency, 0) + each.total_minor
    return totals


def category_totals_of(sums: Sequence[CategorySum]) -> CategoryTotals:
    """Per direction and currency, each category's total, in the sums' order (biggest first)."""
    totals: CategoryTotals = {}
    for each in sums:
        per_category = totals.setdefault(each.direction, {}).setdefault(each.currency, {})
        per_category[each.category] = each.total_minor
    return totals


def entry_ids_from(values: Iterable[object]) -> list[uuid.UUID]:
    """The entry ids among what a model sent. One it made up ("entry-12", "") is skipped,
    not fatal: a bad id raised ValueError and the whole answer failed."""
    parsed: list[uuid.UUID] = []
    for value in values:
        try:
            parsed.append(uuid.UUID(str(value)))
        except ValueError:
            continue
    return parsed


async def photos_for(
    connection: AsyncConnection, owner: Owner, entry_ids: list[uuid.UUID]
) -> list[dict[str, object]]:
    """Ids of the owner's files attached to these entries; never the files themselves (A3)."""
    result = await connection.execute(
        select(
            attachments.c.attachment_id, attachments.c.entry_id, attachments.c.document_type
        ).where(
            attachments.c.owner_kind == owner.kind,
            attachments.c.owner_id == owner.owner_id,
            attachments.c.entry_id.in_(entry_ids),
        )
    )
    return [dict(row) for row in result.mappings()]


async def monthly_totals(
    connection: AsyncConnection, owner: Owner, since: date
) -> list[dict[str, object]]:
    """Sums per month, direction and currency from `since` on, for the web's chart."""
    month = func.date_trunc("month", ledger_entries.c.occurred_on).label("month")
    result = await connection.execute(
        select(
            month,
            ledger_entries.c.direction,
            ledger_entries.c.currency,
            func.sum(ledger_entries.c.amount_minor),
        )
        .where(owned_by(owner), ledger_entries.c.occurred_on >= since)
        .group_by(month, ledger_entries.c.direction, ledger_entries.c.currency)
        .order_by(month, ledger_entries.c.direction, ledger_entries.c.currency)
    )
    return [
        {
            "month": first_day.strftime("%Y-%m"),
            "direction": str(direction),
            "currency": currency,
            "total_minor": int(total),
        }
        for first_day, direction, currency, total in result.all()
    ]
