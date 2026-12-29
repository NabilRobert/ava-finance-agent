"""Question recipes (D155) run on made-up entries, through Ava's own login and owner scope:
each figure is worked out by hand from ENTRIES below."""

import uuid
from dataclasses import dataclass
from datetime import date

import pytest

from ava.ask.plain_periods import Period
from ava.ask.plain_replies import RANGE_DASH
from ava.ask.recipes.blocks import Entries, Only, Recipe, Top, Total
from ava.ask.recipes.counted import counted_line
from ava.ask.recipes.run import Counted, run_recipe
from ava.ask.recipes.unnamed_periods import QuestionKind, period_when_none_named
from ava.content.tables import ledger_entries
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person

TODAY = date(2026, 12, 29)
DECEMBER = Period(date(2026, 12, 1), TODAY)
SPENDING, INCOME = EntryDirection.SPENDING, EntryDirection.INCOME


@dataclass(frozen=True)
class Noted:
    day: date
    name: str
    amount: int
    category: str = "Transport"
    currency: str = "IDR"
    direction: EntryDirection = SPENDING


ENTRIES = (
    Noted(date(2026, 11, 14), "Grab", 45_000),
    Noted(date(2026, 12, 9), "Gojek", 20_000),
    Noted(date(2026, 12, 28), "Grab ke kantor", 40_000),
    Noted(date(2026, 12, 21), "Grab Tokyo", 900, currency="JPY"),
    Noted(date(2026, 12, 3), "Sewa kos", 1_500_000, "Tagihan"),
    Noted(date(2026, 12, 5), "Kopi Kenangan", 28_000, "Makan"),
    Noted(date(2026, 12, 2), "Gaji", 8_000_000, "Gaji", direction=INCOME),
)


async def _person_with_entries(
    databases: Databases, entries: tuple[Noted, ...] = ENTRIES
) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        for noted in entries:
            await connection.execute(
                ledger_entries.insert().values(
                    entry_id=uuid.uuid4(), user_id=user_id, transaction_name=noted.name,
                    amount_minor=noted.amount, currency=noted.currency, occurred_on=noted.day,
                    direction=noted.direction, category=noted.category,
                )
            )  # fmt: skip
    return user_id


async def _run(databases: Databases, user_id: uuid.UUID, recipe: Recipe) -> Counted:
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with databases.app.connect() as connection:
        await scope_to(connection, owner)
        return await run_recipe(connection, owner, recipe)


def _names(counted: Counted) -> list[str]:
    return [str(row["transaction_name"]) for row in counted.found.rows]


async def test_a_total_of_several_names_adds_each_currency_apart(databases: Databases) -> None:
    user_id = await _person_with_entries(databases)
    recipe: Recipe = (Entries(DECEMBER), Only("name", ("grab", "gojek")), Total())

    counted = await _run(databases, user_id, recipe)

    assert counted.found.totals == {"spending": {"IDR": 60_000, "JPY": 900}}
    assert counted.found.entry_count == 3
    assert counted_line(counted, "id") == (
        f'Dihitung dari pengeluaran 1{RANGE_DASH}29 Desember 2026, nama berisi "grab" atau '
        '"gojek": 3 catatan.'
    )


async def test_every_date_reaches_back_past_the_month(databases: Databases) -> None:
    user_id = await _person_with_entries(databases)
    recipe: Recipe = (Entries(None), Only("name", ("grab",)), Total())

    counted = await _run(databases, user_id, recipe)

    assert counted.found.totals["spending"]["IDR"] == 85_000  # November's Grab too
    assert counted_line(counted, "en").startswith("Counted from spending every date, names with")


async def test_a_category_total_keeps_only_that_category(databases: Databases) -> None:
    user_id = await _person_with_entries(databases)
    recipe: Recipe = (Entries(DECEMBER), Only("category", ("makan",)), Total())

    counted = await _run(databases, user_id, recipe)

    assert counted.found.totals == {"spending": {"IDR": 28_000}}


async def test_the_top_few_are_the_biggest_within_each_currency(databases: Databases) -> None:
    user_id = await _person_with_entries(databases)

    counted = await _run(databases, user_id, (Entries(DECEMBER), Top(2)))

    # Rupiah's 2 biggest, then yen's own (one yen entry): never ranked against each other.
    assert _names(counted) == ["Sewa kos", "Grab ke kantor", "Grab Tokyo"]
    assert counted_line(counted, "en").endswith(", the 2 biggest in each currency of 5 entries.")


async def test_the_last_time_is_the_newest_entry_with_the_name(databases: Databases) -> None:
    user_id = await _person_with_entries(databases)
    recipe: Recipe = (Entries(None), Only("name", ("grab",)), Top(1, "newest"))

    counted = await _run(databases, user_id, recipe)

    assert _names(counted) == ["Grab ke kantor"]
    assert counted_line(counted, "id").endswith(", yang terbaru dari 3 catatan.")


async def test_both_sides_are_totalled_apart(databases: Databases) -> None:
    user_id = await _person_with_entries(databases)

    counted = await _run(databases, user_id, (Entries(DECEMBER, None), Total()))

    assert counted.found.totals["income"] == {"IDR": 8_000_000}
    assert counted.found.totals["spending"] == {"IDR": 1_588_000, "JPY": 900}


async def test_nothing_found_is_said_in_words(databases: Databases) -> None:
    user_id = await _person_with_entries(databases)
    recipe: Recipe = (Entries(DECEMBER), Only("name", ("ikea",)), Total())

    counted = await _run(databases, user_id, recipe)

    assert counted.found.totals == {}
    assert counted_line(counted, "en") == (
        f'No entries match: spending 1{RANGE_DASH}29 December 2026, names with "ikea".'
    )


async def test_a_recipe_sees_only_its_owner_s_entries(databases: Databases) -> None:
    user_id = await _person_with_entries(databases)
    stranger = await _person_with_entries(databases)

    counted = await _run(databases, user_id, (Entries(None, None), Total()))

    assert counted.found.entry_count == len(ENTRIES)
    assert stranger != user_id


async def test_a_name_matches_a_whole_word_not_part_of_one(databases: Databases) -> None:
    user_id = await _person_with_entries(databases)
    inside: Recipe = (Entries(None), Only("name", ("ngan",)), Top(5, "newest"))  # Kenangan
    start: Recipe = (Entries(None), Only("name", ("kant",)), Top(5, "newest"))  # kantor
    whole: Recipe = (Entries(None), Only("name", ("kantor",)), Top(5, "newest"))

    assert _names(await _run(databases, user_id, inside)) == []
    assert _names(await _run(databases, user_id, start)) == []
    assert _names(await _run(databases, user_id, whole)) == ["Grab ke kantor"]


@pytest.mark.parametrize(
    ("word", "ending"),
    [
        ("kopi", "Kopinya Bu Sri"),
        ("kopi", "Kopiku pagi"),
        ("kopi", "Kopi2 kantor"),
        ("air", "Airnya"),
    ],
)
async def test_a_name_with_an_indonesian_ending_is_the_same_word(
    databases: Databases, word: str, ending: str
) -> None:
    """-nya, -ku, -mu and a doubled "2" leave the word as it is (plain_tokens.NAME_ENDINGS)."""
    entries = (Noted(date(2026, 12, 10), ending, 20_000),)
    user_id = await _person_with_entries(databases, entries)
    recipe: Recipe = (Entries(DECEMBER), Only("name", (word,)), Top(5, "newest"))

    assert _names(await _run(databases, user_id, recipe)) == [ending]


@pytest.mark.parametrize(
    ("word", "kept", "left_out"),
    [
        ("air", "Air galon", "AirAsia ke Bali"),
        ("tol", "Tol Cipularang", "Tolak Angin"),
        ("tea", "Iced tea", "Team lunch"),
        ("kopi", "Kopi susu", "Kopiko"),
        ("rent", "Rent December", "Rental mobil"),
    ],
)
async def test_a_name_never_counts_a_longer_word_it_starts(
    databases: Databases, word: str, kept: str, left_out: str
) -> None:
    """Bug 210: "air" counted "AirAsia", "tol" "Tolak Angin"."""
    day = date(2026, 12, 10)
    entries = (Noted(day, kept, 20_000), Noted(day, left_out, 1_500_000))
    user_id = await _person_with_entries(databases, entries)
    recipe: Recipe = (Entries(DECEMBER), Only("name", (word,)), Top(5, "newest"))

    assert _names(await _run(databases, user_id, recipe)) == [kept]


async def test_a_name_with_a_percent_sign_matches_no_other_name(databases: Databases) -> None:
    user_id = await _person_with_entries(databases)
    recipe: Recipe = (Entries(None), Only("name", ("%",)), Total())

    counted = await _run(databases, user_id, recipe)

    assert counted.found.entry_count == 0


@pytest.mark.parametrize(
    ("kind", "period"),
    [
        ("named_total", DECEMBER),
        ("spending_total", DECEMBER),
        ("category_total", DECEMBER),
        ("biggest", DECEMBER),
        ("list", DECEMBER),
        ("last_time", None),  # the last time may be months ago: every date
    ],
)
def test_a_question_naming_no_period_means_this_month_except_the_last_time(
    kind: QuestionKind, period: Period | None
) -> None:
    assert period_when_none_named(kind, TODAY) == period
