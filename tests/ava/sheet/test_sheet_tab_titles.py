"""Yosan's tab names beside the person's own tabs (src/ava/sheet/render/view.py: tab_title):
Google refuses two tabs with one title and fails the whole write, which would pause the
sheet. A name the person's tab already has goes to Yosan's as "… (Yosan)", and the formulas
that name the tab follow it."""

from dataclasses import replace
from datetime import UTC, datetime

from sqlalchemy import update

from ava.content.sheet_tables import SheetLanguage, sheet_connections
from ava.sheet.google import Tab
from ava.sheet.google_json import JsonValue
from ava.sheet.render import render_parts
from ava.sheet.render.view import SheetView
from ava.sheet.update import Outcome, update_sheet
from tests.ava.sheet.test_sheet_entries import add_entry, switch_entries
from tests.ava.sheet.test_sheet_render_grid import view_of
from tests.conftest import Databases
from tests.support.sheet_fakes import FakeSheets
from tests.support.sheet_people import Person, connect_person, services_for

NOW = datetime(2026, 12, 14, 3, 0, tzinfo=UTC)


def _view(*taken: str) -> SheetView:
    return replace(view_of([]), taken_titles=frozenset(taken))


def _add_own_tab(sheets: FakeSheets, person: Person, title: str) -> None:
    sheet = sheets.sheets[person.sheet_id]
    sheet.tabs.append(Tab(9999, title, len(sheet.tabs)))


def _formulas(value: JsonValue) -> list[str]:
    """Every SUMIFS formula in a batch, however deep."""
    inners: list[JsonValue]
    if isinstance(value, list):
        inners = value
    elif isinstance(value, dict):
        formula = value.get("formulaValue")
        if isinstance(formula, str) and formula.startswith("=SUMIFS"):
            return [formula]
        inners = list(value.values())
    else:
        return []
    found: list[str] = []
    for inner in inners:
        found += _formulas(inner)
    return found


def _titles(sheets: FakeSheets, person: Person) -> list[str]:
    return [tab.title for tab in sheets.sheets[person.sheet_id].tabs]


def test_a_name_no_tab_has_stays_as_it_is() -> None:
    assert _view("Budget").tab_title("Catatan") == "Catatan"


def test_a_name_the_persons_tab_has_in_any_case_gets_yosans_mark() -> None:
    assert _view("catatan").tab_title("Catatan") == "Catatan (Yosan)"
    assert _view("Catatan", "Catatan (Yosan)").tab_title("Catatan") == "Catatan (Yosan 2)"


async def test_switching_catatan_on_beside_the_persons_own_catatan_tab(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    _add_own_tab(sheets, person, "Catatan")
    await switch_entries(databases, person.user_id, is_on=True)
    await add_entry(databases, person.user_id, "Kopi")
    outcome = await update_sheet(
        databases.app, services_for(sheets), person.user_id, NOW, render_parts
    )
    formulas = _formulas(sheets.sheets[person.sheet_id].batches[-1])
    assert outcome == Outcome.WRITTEN
    assert "Catatan (Yosan)" in _titles(sheets, person)
    assert formulas  # Per bulan's sums, each reading Yosan's tab, not the person's
    assert all("'Catatan (Yosan)'!" in formula for formula in formulas)


async def test_a_new_sheet_language_beside_the_persons_own_summary_tab(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    person = await connect_person(databases.owner, sheets)
    _add_own_tab(sheets, person, "Summary")
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(sheet_connections).values(language=SheetLanguage.EN, written_hash=None)
        )
    outcome = await update_sheet(
        databases.app, services_for(sheets), person.user_id, NOW, render_parts
    )
    assert outcome == Outcome.WRITTEN
    assert "Summary (Yosan)" in _titles(sheets, person)
