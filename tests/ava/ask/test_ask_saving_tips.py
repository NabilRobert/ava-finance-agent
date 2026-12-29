"""Saving tips through Ask (D156 part 2): code writes them from the month's own category
totals, with no model and no judge, checked like any answer code writes from figures; early
in a month, last month's. The person's entries are the plain questions' December 2025 ones."""

import uuid
from datetime import date

import pytest

from ava.ask import answer
from ava.ask.saving_tips_reply import TEXTS
from ava.content.tables import ledger_entries

from ...conftest import Databases
from ...support.ava_client import add_person

# The plain questions' own person and way of asking, shared rather than copied.
from .test_ask_plain_questions import _ask, _route_of  # pyright: ignore[reportPrivateUsage]

TIPS = "gimana biar hemat"


def _today_is(monkeypatch: pytest.MonkeyPatch, day: date) -> None:
    async def owner_today(*_args: object) -> date:
        return day

    monkeypatch.setattr(answer, "owner_today", owner_today)


async def test_tips_come_from_the_months_totals_with_no_model_and_no_judge(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    _today_is(monkeypatch, date(2025, 12, 20))

    asked = await _ask(databases, TIPS)

    need_line, rupiah, yen = asked.text.split("\n\n")
    assert need_line == "Rupiah:\nYang paling besar Tagihan, Rp461.000, tapi itu kebutuhan."
    assert rupiah.splitlines()[:1] == ["Yang bisa dikurangi bulan ini:"]
    assert rupiah.splitlines()[1].startswith("1. Makan, Rp77.000. ")
    assert yen.splitlines()[:2] == ["Yen:", "Yang bisa dikurangi bulan ini:"]
    assert yen.splitlines()[2].startswith("1. Makan, ¥1,200. ")
    assert (asked.model_calls, asked.judged) == ([], [])
    assert await _route_of(databases, asked.done["request_id"]) == "saving_tips"


async def test_tips_are_checked_and_shown_with_no_warning(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    _today_is(monkeypatch, date(2025, 12, 20))

    asked = await _ask(databases, TIPS)

    assert asked.done["is_grounded"] is True
    assert asked.done["entry_count"] == 4


async def test_early_in_a_month_the_tips_use_last_month_and_say_so(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    _today_is(monkeypatch, date(2026, 1, 2))

    asked = await _ask(databases, "how can i save more", language="en")

    assert asked.text.startswith(TEXTS["en"].uses_last_month)
    assert "What you could cut back on last month:" in asked.text


async def test_no_spending_noted_says_how_to_start(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    _today_is(monkeypatch, date(2026, 3, 15))

    asked = await _ask(databases, TIPS)

    assert asked.text == TEXTS["id"].nothing_noted


async def test_lainnya_names_its_entries_but_never_one_with_a_number(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    _today_is(monkeypatch, date(2025, 12, 20))
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        for name, amount in [("Parkir", 40_000), ("Token 20", 30_000), ("Makan siang", 20_000)]:
            category = "Makan" if name == "Makan siang" else "Lainnya"
            await connection.execute(
                ledger_entries.insert().values(
                    entry_id=uuid.uuid4(),
                    user_id=user_id,
                    transaction_name=name,
                    amount_minor=amount,
                    currency="IDR",
                    occurred_on=date(2025, 12, 5),
                    category=category,
                )
            )

    asked = await _ask(databases, TIPS, user_id=user_id)

    assert asked.text.endswith("Lainnya, Rp70.000, isinya Parkir.")
    assert asked.done["is_grounded"] is True
