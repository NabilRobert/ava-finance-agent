"""Where this month's money went (D155), through /v1/questions: this month against the same
days last month, the categories that rose most with their biggest entries, no model, never
a "why" and never "boros". Entries sit on the first day of each month, so the same-days cut
never leaves one out."""

import uuid
from datetime import date, timedelta

import pytest

from ava.content.tables import ledger_entries

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.recipe_people import ask, note, pin_clock, route_of, today_of


async def _months(databases: Databases) -> tuple[uuid.UUID, date, date]:
    user_id = await add_person(databases.app)
    this_month = (await today_of(databases, user_id)).replace(day=1)
    last_month = (this_month - timedelta(days=1)).replace(day=1)
    return user_id, this_month, last_month


async def _person_spending_more_on_transport(databases: Databases) -> uuid.UUID:
    user_id, this_month, last_month = await _months(databases)
    await note(
        databases, user_id,
        (this_month, "Grab ke kantor", 150_000, "Transport"),
        (this_month, "Gojek", 80_000, "Transport"),
        (this_month, "Kopi susu", 30_000, "Makan"),
        (this_month, "Makan siang", 50_000, "Makan"),
        (last_month, "Grab", 30_000, "Transport"),
        (last_month, "Makan malam", 100_000, "Makan"),
    )  # fmt: skip
    return user_id


async def test_kenapa_aku_boros_says_where_the_money_went_by_category(
    databases: Databases,
) -> None:
    user_id = await _person_spending_more_on_transport(databases)

    answered = await ask(databases, user_id, "kenapa aku boros?")

    assert answered.model_calls == []
    assert "Rp310.000" in answered.text and "Rp130.000" in answered.text
    assert "Rp180.000 lebih banyak." in answered.text
    assert "Kategori yang paling naik:\n\nTransport: Rp230.000, naik Rp200.000 dari Rp30.000." in (
        answered.text
    )
    assert "- Grab ke kantor |" in answered.text and "- Gojek |" in answered.text
    assert "Makan:" not in answered.text  # it fell, so it isn't among those that rose
    assert "Ini menunjukkan ke mana uangnya, bukan kenapa." in answered.text
    assert "boros" not in answered.text.lower()
    assert answered.final["is_grounded"] is True


async def test_where_it_went_in_english_says_up_and_not_why(databases: Databases) -> None:
    user_id = await _person_spending_more_on_transport(databases)

    answered = await ask(databases, user_id, "why am i spending so much")

    assert answered.model_calls == []
    assert "Transport: Rp230.000, up Rp200.000 from Rp30.000." in answered.text
    assert "This shows where the money went, not why." in answered.text
    assert answered.final["is_grounded"] is True


async def test_with_nothing_last_month_it_shows_only_where_it_went_and_says_so(
    databases: Databases,
) -> None:
    user_id, this_month, _ = await _months(databases)
    await note(
        databases, user_id,
        (this_month, "Kopi susu", 30_000, "Makan"),
        (this_month, "Grab", 20_000, "Transport"),
    )  # fmt: skip

    answered = await ask(databases, user_id, "habis ke mana?")

    assert answered.model_calls == []
    assert "belum ada pembanding" in answered.text
    assert "Kategori terbesar:\n\nMakan: Rp30.000." in answered.text
    assert "lebih banyak" not in answered.text
    assert answered.final["is_grounded"] is True


async def test_nothing_spent_this_month_goes_to_the_ai(databases: Databases) -> None:
    user_id, _, last_month = await _months(databases)
    await note(databases, user_id, (last_month, "Grab", 30_000, "Transport"))

    answered = await ask(databases, user_id, "lebih boros ga?")

    assert answered.model_calls != []


async def test_a_why_about_one_name_goes_to_the_ai(databases: Databases) -> None:
    user_id = await _person_spending_more_on_transport(databases)

    answered = await ask(databases, user_id, "kenapa grab naik?")

    assert answered.model_calls != []


async def test_a_category_cites_only_entries_in_its_own_currency(databases: Databases) -> None:
    user_id = await _person_spending_more_on_transport(databases)
    this_month = (await today_of(databases, user_id)).replace(day=1)
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(), user_id=user_id, transaction_name="Suica",
                amount_minor=2_000, currency="JPY", occurred_on=this_month,
                direction="spending", category="Transport",
            )
        )  # fmt: skip

    answered = await ask(databases, user_id, "kenapa aku boros?")

    rupiah_transport = answered.text.split("Transport: Rp230.000")[1].split("\n\n")[0]
    assert "Suica" not in rupiah_transport
    assert "Transport: ¥2,000, sebelumnya belum ada.\n- Suica |" in answered.text
    assert answered.final["is_grounded"] is True


async def test_more_than_last_month_says_where_the_money_went(databases: Databases) -> None:
    user_id = await _person_spending_more_on_transport(databases)

    answered = await ask(databases, user_id, "am i spending more than last month?")

    assert answered.model_calls == []
    assert "Rp310.000" in answered.text and "Rp130.000" in answered.text
    assert "Transport: Rp230.000, up Rp200.000 from Rp30.000." in answered.text
    assert "- Grab ke kantor |" in answered.text


async def test_more_than_last_month_with_nothing_then_shows_the_biggest_categories(
    databases: Databases,
) -> None:
    user_id, this_month, _ = await _months(databases)
    await note(databases, user_id, (this_month, "Kopi susu", 30_000, "Makan"))

    answered = await ask(databases, user_id, "lebih boros ga dari bulan lalu?")

    assert answered.model_calls == []
    assert "belum ada pembanding" in answered.text
    assert "Kategori terbesar:\n\nMakan: Rp30.000." in answered.text


@pytest.mark.parametrize("question", ["where did my money go this month?", "where did my money go"])
async def test_where_did_my_money_go_compares_with_last_month_with_recipes_on(
    databases: Databases, question: str
) -> None:
    user_id = await _person_spending_more_on_transport(databases)

    answered = await ask(databases, user_id, question)

    assert answered.model_calls == []
    assert await route_of(databases, answered) == "recipe_question"
    assert "Rp310.000" in answered.text and "Rp130.000" in answered.text
    assert "Transport: Rp230.000, up Rp200.000 from Rp30.000." in answered.text


async def test_where_did_my_money_go_stays_d125_by_category_with_recipes_off(
    databases: Databases,
) -> None:
    user_id = await _person_spending_more_on_transport(databases)

    answered = await ask(databases, user_id, "where did my money go this month?", is_on=False)

    assert await route_of(databases, answered) == "plain_question"
    assert "Spending by category" in answered.text and "Rp130.000" not in answered.text


async def test_where_did_my_money_go_last_month_stays_d125_with_recipes_on(
    databases: Databases,
) -> None:
    user_id = await _person_spending_more_on_transport(databases)

    answered = await ask(databases, user_id, "where did my money go last month?")

    assert await route_of(databases, answered) == "plain_question"
    assert "Spending by category" in answered.text and "Rp310.000" not in answered.text


@pytest.mark.parametrize(
    "question",
    [
        "kok pengeluaranku gede banget bulan ini",
        "duitku cepet banget abisnya",
        "borosnya di mana sih",
        "where's my money going",
        "am i overspending compared to last month",
    ],
)
async def test_casual_ways_to_ask_where_it_went_are_answered_by_code(
    databases: Databases, question: str
) -> None:
    user_id = await _person_spending_more_on_transport(databases)

    answered = await ask(databases, user_id, question)

    assert answered.model_calls == []
    assert "Rp200.000" in answered.text  # Transport's rise
    assert answered.final["is_grounded"] is True


async def test_today_s_day_said_in_the_question_is_answered_by_code(databases: Databases) -> None:
    user_id = await _person_spending_more_on_transport(databases)
    today = await today_of(databases, user_id)

    answered = await ask(
        databases, user_id, f"kok udah abis segini ya padahal baru tanggal {today.day}"
    )

    assert answered.model_calls == []
    assert "Ini menunjukkan ke mana uangnya, bukan kenapa." in answered.text


async def test_why_last_month_rose_is_not_answered_about_this_month(databases: Databases) -> None:
    user_id, this_month, last_month = await _months(databases)
    await note(
        databases, user_id,
        (this_month, "Nasi uduk", 15_000, "Makan"),
        (last_month, "Tiket pesawat", 1_200_000, "Transport"),
    )  # fmt: skip

    answered = await ask(databases, user_id, "kenapa pengeluaran naik bulan lalu")

    assert answered.model_calls != []  # it asks about last month, not this one


async def test_money_gone_on_what_is_compared_with_last_month(databases: Databases) -> None:
    user_id = await _person_spending_more_on_transport(databases)

    answered = await ask(databases, user_id, "uangku habis buat apa bulan ini")

    assert answered.model_calls == []
    assert "Rp180.000 lebih banyak." in answered.text  # not this month's biggest entries alone
    assert "Kategori yang paling naik:" in answered.text


async def test_with_nothing_on_the_same_days_last_month_it_names_those_dates(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    pin_clock(monkeypatch, date(2026, 12, 14))
    user_id = await add_person(databases.app)
    await note(
        databases, user_id,
        (date(2026, 12, 3), "Kopi susu", 20_000, "Makan"),
        (date(2026, 11, 20), "Grab", 30_000, "Transport"),  # after the same days
    )  # fmt: skip

    answered = await ask(databases, user_id, "kenapa aku boros?")

    assert answered.model_calls == []
    assert (
        "Pada 1\u201314 November 2026 belum ada pengeluaran yang dicatat, jadi belum ada "
        "pembanding untuk tanggal yang sama; ini ke mana saja uangnya."
    ) in answered.text
