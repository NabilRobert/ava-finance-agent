"""Connecting a sheet (design, section 1): the checks a shared sheet passes before Yosan
builds its tabs, the same for the web and Telegram.

The checks run in the design's order, and the first that fails answers. Two departures
from the table's order, both so a failed check costs nothing it needn't:
- **Too many tries** is counted right after the link is read, before any call to Google,
  since the limit is there to save Google's shared quota.
- **An expired code** is found after the emptiness check but before the first write, so a
  sheet is never half-built under a code that no longer counts.

The code is checked before emptiness, so a sheet that isn't the person's tells them nothing
about what's in it. A check costs at most two reads: the tabs, then the first tab's values.
What's read is compared and dropped, never kept or logged (section 4). Checks take turns
per person (`take_turn`), so two at once can't both pass the emptiness check and build twice.

On success the theme's two template tabs are copied in, the original empty tab is deleted,
and the person's `sheet_connections` row is written (or replaced: "Ganti sheet") with the
sheet's id sealed. The tabs are filled in the same request that deletes the empty tab, so the
template's made-up rows never show; the queue still writes once more (`make_due`), which also
covers a change made while the check ran. An earlier sheet is let go here, its Catatan tab
ids with it (`NO_ENTRIES_TABS`); its "stopped" line is the caller's to add (section 4).
"""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Final

from limits import RateLimitItemPerHour
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.sheet_tables import (
    DEFAULT_THEME,
    NO_ENTRIES_TABS,
    SheetLanguage,
    SheetStatus,
    SheetTheme,
    sheet_connections,
    sheet_updates,
)
from ava.content.tables import users
from ava.lists.own_lists import take_turn
from ava.offered_languages import offered_or_fallback
from ava.sheet.drawing import SheetSetup, read_view
from ava.sheet.due import make_due
from ava.sheet.google import SheetsError, SheetsErrorKind, Tab
from ava.sheet.google_json import Request
from ava.sheet.link import (
    LinkCode,
    code_key,
    code_matches,
    delete_code,
    new_code,
    sheet_id_from,
    stored_code,
)
from ava.sheet.render import render_update
from ava.sheet.sealing import seal_sheet_id
from ava.sheet.services import SheetServices
from ava.sheet.templates import CopiedTabs, copy_both

CHECKS_PER_HOUR: Final = 10  # each check costs two of the 60 reads a minute all sheets share
FALLBACK_LANGUAGE = SheetLanguage.ID  # Indonesian, Yosan's first language, when none is known
GOOGLE_DIDNT_ANSWER = (SheetsErrorKind.BUSY, SheetsErrorKind.UNAVAILABLE)
CHECK_TURN = "sheet_check"


class ConnectProblem(StrEnum):
    NOT_A_SHEETS_LINK = "not_a_sheets_link"
    CANT_OPEN = "cant_open"  # not shared, deleted, or a wrong link: Google says the same
    WRONG_CODE = "wrong_code"
    NOT_EMPTY = "not_empty"
    VIEWER_ONLY = "viewer_only"
    CODE_EXPIRED = "code_expired"
    GOOGLE_BUSY = "google_busy"
    TOO_MANY_TRIES = "too_many_tries"


@dataclass(frozen=True)
class SheetCheck:
    user_id: uuid.UUID
    link: str
    theme: SheetTheme | None
    language: SheetLanguage | None  # None: the person's own language
    now: datetime


@dataclass(frozen=True)
class CheckResult:
    problem: ConnectProblem | None  # None: connected
    new_code: LinkCode | None = None  # with CODE_EXPIRED


class MissingTemplateError(RuntimeError):
    def __init__(self, theme: SheetTheme) -> None:
        name = f"AVA_SHEET_TEMPLATE_{theme.value.upper()}"
        super().__init__(f"{name} is not set: see docs/deploy.md, Google Sheet")


class CheckLimit:
    """At most 10 checks an hour per person, web and bot together. Counts live in memory, as
    src/ava/limits/rate_limits.py's do, so a restart resets them."""

    def __init__(self, per_hour: int = CHECKS_PER_HOUR) -> None:
        self._limit = RateLimitItemPerHour(per_hour)
        self._limiter = MovingWindowRateLimiter(MemoryStorage())

    def admit(self, user_id: uuid.UUID) -> bool:
        return self._limiter.hit(self._limit, str(user_id), "sheet check")


class _Refused(Exception):
    def __init__(self, problem: ConnectProblem) -> None:
        super().__init__(problem.value)
        self.problem = problem


async def check_sheet(
    connection: AsyncConnection, services: SheetServices, limit: CheckLimit, check: SheetCheck
) -> CheckResult:
    """Every check in order; on success the sheet is built and connected."""
    sheet_id = sheet_id_from(check.link)
    if sheet_id is None:
        return CheckResult(ConnectProblem.NOT_A_SHEETS_LINK)
    if not limit.admit(check.user_id):
        return CheckResult(ConnectProblem.TOO_MANY_TRIES)
    # One check at a time per person: two at once (a double tap, or the web and Telegram)
    # would both find the sheet empty and build its tabs twice. The second waits for the
    # first's transaction, then finds the code used up.
    await take_turn(connection, CHECK_TURN, check.user_id)
    check = await _with_kept_choices(connection, check)
    stored = await stored_code(connection, check.user_id)
    if stored is None:  # never asked for one, or already used: a code is needed either way
        return await _with_new_code(connection, services, check)
    try:
        first_tab = await _read_and_match(services, check.user_id, sheet_id, stored["code_hash"])
        if stored["expires_at"] <= check.now:
            return await _with_new_code(connection, services, check)
        check = await _with_choices_settled(connection, check)
        tabs = await _build(connection, services, check, sheet_id, first_tab)
    except _Refused as refused:
        return CheckResult(refused.problem)
    await _save(connection, services, check, sheet_id, tabs)
    return CheckResult(None)


async def _with_kept_choices(connection: AsyncConnection, check: SheetCheck) -> SheetCheck:
    """Ganti sheet keeps the old sheet's theme and language where the check names none (a
    Telegram check names neither), so a replace on Telegram doesn't undo what was picked on
    the web. Resolved before the template is picked, which follows the theme."""
    if check.theme is not None and check.language is not None:
        return check
    found = await connection.execute(
        select(sheet_connections.c.theme, sheet_connections.c.language).where(
            sheet_connections.c.user_id == check.user_id
        )
    )
    old = found.first()
    if old is None:
        return check
    theme = check.theme or SheetTheme(old.theme)
    language = check.language or SheetLanguage(old.language)
    return replace(check, theme=theme, language=language)


async def _with_new_code(
    connection: AsyncConnection, services: SheetServices, check: SheetCheck
) -> CheckResult:
    code = await new_code(connection, services.master_key, check.user_id, check.now)
    return CheckResult(ConnectProblem.CODE_EXPIRED, code)


def _problem_of(error: SheetsError, *, is_write: bool) -> ConnectProblem:
    """What a refusal from Google means here; Yosan's own mistake (400) isn't one."""
    if error.kind in GOOGLE_DIDNT_ANSWER:
        return ConnectProblem.GOOGLE_BUSY
    if error.kind == SheetsErrorKind.FORBIDDEN and is_write:
        return ConnectProblem.VIEWER_ONLY  # it opened for reading: shared, but not as Editor
    if error.kind in (SheetsErrorKind.NOT_FOUND, SheetsErrorKind.FORBIDDEN):
        return ConnectProblem.CANT_OPEN
    raise error


def _whole_tab(title: str) -> str:
    """A1 notation for a whole tab; a quote in the title is doubled, as Google expects."""
    escaped = title.replace("'", "''")
    return f"'{escaped}'"


async def _read_and_match(
    services: SheetServices, user_id: uuid.UUID, sheet_id: str, code_hash: bytes
) -> Tab:
    """The two reads, then the code before emptiness. Returns the person's empty tab."""
    try:
        spreadsheet = await services.sheets.read_spreadsheet(sheet_id)
        first_tab = min(spreadsheet.tabs, key=lambda tab: tab.index)
        values = await services.sheets.read_values(sheet_id, _whole_tab(first_tab.title))
    except SheetsError as error:
        raise _Refused(_problem_of(error, is_write=False)) from None
    a1 = values[0][0] if values and values[0] else None
    if not code_matches(code_key(services.master_key), user_id, a1, code_hash):
        raise _Refused(ConnectProblem.WRONG_CODE)
    if len(spreadsheet.tabs) != 1 or not _has_only_a1(values):
        raise _Refused(ConnectProblem.NOT_EMPTY)
    return first_tab


def _has_only_a1(values: list[list[object]]) -> bool:
    for row_number, row in enumerate(values):
        for column_number, cell in enumerate(row):
            if (row_number, column_number) != (0, 0) and cell not in ("", None):
                return False
    return True


async def _with_choices_settled(connection: AsyncConnection, check: SheetCheck) -> SheetCheck:
    theme = check.theme or DEFAULT_THEME
    language = check.language or await _person_language(connection, check.user_id)
    return replace(check, theme=theme, language=language)


async def _build(
    connection: AsyncConnection,
    services: SheetServices,
    check: SheetCheck,
    sheet_id: str,
    empty_tab: Tab,
) -> CopiedTabs:
    """The theme's two tabs copied in, then, in one request, the person's empty tab deleted
    and both tabs filled. The template's rows are never seen: "Connected" comes only after
    the fill. The first copy is the first write, so a Viewer share is found here."""
    theme = check.theme or DEFAULT_THEME
    language = check.language or FALLBACK_LANGUAGE
    template_id = services.templates.get(theme)
    if template_id is None:
        raise MissingTemplateError(theme)
    try:
        tabs = await copy_both(services.sheets, template_id, sheet_id)
        setup = SheetSetup(language, theme, tabs.summary.tab_id, tabs.holdings.tab_id)
        view = await read_view(connection, check.user_id, setup, check.now)
        delete_empty_tab: Request = {"deleteSheet": {"sheetId": empty_tab.tab_id}}
        await services.sheets.batch_update(sheet_id, [delete_empty_tab, *render_update(view)])
    except SheetsError as error:
        await _undo_copies(services, sheet_id, empty_tab)
        raise _Refused(_problem_of(error, is_write=True)) from None
    return tabs


async def _undo_copies(services: SheetServices, sheet_id: str, empty_tab: Tab) -> None:
    """A build that failed halfway leaves the sheet as it was, so 🔁 Coba lagi can pass. The
    sheet had only its empty tab when the checks passed, so every other tab is Yosan's copy."""
    try:
        spreadsheet = await services.sheets.read_spreadsheet(sheet_id)
        copies = [tab for tab in spreadsheet.tabs if tab.tab_id != empty_tab.tab_id]
        if copies:
            deletions: list[Request] = [{"deleteSheet": {"sheetId": tab.tab_id}} for tab in copies]
            await services.sheets.batch_update(sheet_id, deletions)
    except SheetsError:
        return  # best effort: the next check then says "not empty", and a new sheet works


async def _person_language(connection: AsyncConnection, user_id: uuid.UUID) -> SheetLanguage:
    stored = await connection.scalar(select(users.c.language).where(users.c.user_id == user_id))
    known = {language.value for language in SheetLanguage}
    if stored not in known:
        return FALLBACK_LANGUAGE
    return SheetLanguage(offered_or_fallback(stored))  # a saved Japanese writes English (D154)


async def _save(
    connection: AsyncConnection,
    services: SheetServices,
    check: SheetCheck,
    sheet_id: str,
    tabs: CopiedTabs,
) -> None:
    """The connection written, or replaced in full; the code used up; the sheet due now."""
    sealed = await seal_sheet_id(connection, services.master_key, check.user_id, sheet_id)
    values = {
        "sealed_sheet_id": sealed,
        "summary_tab_id": tabs.summary.tab_id,
        "holdings_tab_id": tabs.holdings.tab_id,
        "theme": check.theme or DEFAULT_THEME,
        "language": check.language or await _person_language(connection, check.user_id),
        "status": SheetStatus.CONNECTED,
        "lost_reason": None,
        "connected_at": check.now,
        "written_at": None,
        "lost_at": None,
        "written_hash": None,
        **NO_ENTRIES_TABS,
    }
    added = insert(sheet_connections).values(user_id=check.user_id, **values)
    await connection.execute(
        added.on_conflict_do_update(index_elements=[sheet_connections.c.user_id], set_=values)
    )
    await delete_code(connection, check.user_id)
    # A replaced sheet's waiting update (its tries and error) belonged to the old sheet.
    await connection.execute(delete(sheet_updates).where(sheet_updates.c.user_id == check.user_id))
    await make_due(connection, check.user_id, check.now)
