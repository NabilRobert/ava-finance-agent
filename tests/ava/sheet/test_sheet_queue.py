"""The sheet queue's loop and the price refresh's spread (src/ava/sheet/queue.py), on a fake
clock: the design's "done when" item 3 (section 7). Saves in a row make one write, a save
shows within 2.5 minutes, no 60 seconds hold more than 50 writes, a busy answer waits a
minute, and a restart loses nothing."""

import asyncio
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.content.sheet_tables import sheet_updates
from ava.content.tables import users
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.sheet import queue
from ava.sheet.due import make_due
from ava.sheet.google import SheetsErrorKind
from ava.sheet.google_json import Request
from ava.sheet.queue import (
    CALLS_PER_MINUTE,
    LOCK_RETRY_SECONDS,
    QUEUE_LOCK_KEY,
    drain_due,
    queue_refresh,
    queue_running,
    run_sheet_queue,
)
from ava.sheet.render import SheetParts
from ava.sheet.render.view import SheetView

from ...conftest import Databases
from ...support.sheet_fakes import FakeSheets
from ...support.sheet_people import (
    FakeClock,
    Person,
    add_savings,
    connect_person,
    note_render,
    services_for,
)

SAVES = 20
SETTLE_TICKS = 50
MORE_THAN_A_MINUTES_WORTH = 60
LONGEST_SAVE_TO_SHEET = timedelta(minutes=2, seconds=30)
RUN_FOR = timedelta(minutes=5)
SPREAD = timedelta(seconds=1.5)  # 40 a minute


class DeletedMidWrite(FakeSheets):
    """The person's account deleted while Yosan's write is on its way; Google answers 503."""

    def __init__(self, clock: FakeClock, owner: AsyncEngine) -> None:
        super().__init__(clock.seconds)
        self.owner = owner
        self.gone: Person | None = None

    async def batch_update(self, sheet_id: str, requests: Sequence[Request]) -> None:
        if self.gone is not None and sheet_id == self.gone.sheet_id:
            async with self.owner.begin() as connection:
                await connection.execute(delete(users).where(users.c.user_id == self.gone.user_id))
            self.fail_on("batch_update", SheetsErrorKind.UNAVAILABLE)
        await super().batch_update(sheet_id, requests)


async def _run_until_cancelled(databases: Databases, sheets: FakeSheets, clock: FakeClock) -> None:
    with pytest.raises(asyncio.CancelledError):
        await run_sheet_queue(databases.app, services_for(sheets), note_render, clock, clock.sleep)


async def _save(databases: Databases, person: Person) -> None:
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=person.user_id))
        await add_savings(connection, person.user_id, "tabungan", 1_000)


async def _people_due(
    databases: Databases, sheets: FakeSheets, count: int, at: datetime
) -> list[Person]:
    people = [await connect_person(databases.owner, sheets) for _ in range(count)]
    async with databases.owner.begin() as connection:
        for index, person in enumerate(people):
            await make_due(connection, person.user_id, at + timedelta(milliseconds=index))
    return people


def _batch_times(sheets: FakeSheets) -> list[float]:
    return sorted(call.at for call in sheets.calls if call.method == "batch_update")


def _most_in_any_minute(times: list[float]) -> int:
    return max(sum(1 for later in times if start <= later < start + 60) for start in times)


async def _queue_length(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(sheet_updates)) or 0


async def test_twenty_saves_in_ten_seconds_make_one_write(databases: Databases) -> None:
    start = datetime.now(UTC)
    clock = FakeClock(start, stop_at=start + RUN_FOR)
    sheets = FakeSheets(clock.seconds)
    person = await connect_person(databases.owner, sheets)
    services = services_for(sheets)
    for _ in range(SAVES):
        await _save(databases, person)
        # The queue looks between saves, on the database's own clock, and finds nothing due.
        await drain_due(databases.app, services, note_render, lambda: datetime.now(UTC))
    await _run_until_cancelled(databases, sheets, clock)
    assert len(sheets.sheets[person.sheet_id].batches) == 1


async def test_a_save_shows_within_two_and_a_half_minutes(databases: Databases) -> None:
    start = datetime.now(UTC)
    clock = FakeClock(start, stop_at=start + RUN_FOR)
    sheets = FakeSheets(clock.seconds)
    person = await connect_person(databases.owner, sheets)
    await _save(databases, person)
    await _run_until_cancelled(databases, sheets, clock)
    assert _batch_times(sheets)[0] <= (start + LONGEST_SAVE_TO_SHEET).timestamp()


async def test_many_due_sheets_never_pass_50_writes_in_any_minute(databases: Databases) -> None:
    start = datetime.now(UTC)
    clock = FakeClock(start, stop_at=start + RUN_FOR)
    sheets = FakeSheets(clock.seconds)
    await _people_due(databases, sheets, MORE_THAN_A_MINUTES_WORTH, start)
    await _run_until_cancelled(databases, sheets, clock)
    assert len(_batch_times(sheets)) == MORE_THAN_A_MINUTES_WORTH
    assert _most_in_any_minute(_batch_times(sheets)) == CALLS_PER_MINUTE


async def test_a_busy_answer_holds_every_sheet_for_a_minute(databases: Databases) -> None:
    start = datetime.now(UTC)
    clock = FakeClock(start, stop_at=start + RUN_FOR)
    sheets = FakeSheets(clock.seconds)
    await _people_due(databases, sheets, 2, start)
    sheets.fail_next(SheetsErrorKind.BUSY)
    await _run_until_cancelled(databases, sheets, clock)
    busy, after = sheets.calls[0].at, sheets.calls[1].at
    assert after - busy >= timedelta(minutes=1).total_seconds()


async def test_a_busy_sheet_is_written_after_a_minute(databases: Databases) -> None:
    start = datetime.now(UTC)
    clock = FakeClock(start, stop_at=start + RUN_FOR)
    sheets = FakeSheets(clock.seconds)
    first, _ = await _people_due(databases, sheets, 2, start)
    sheets.fail_next(SheetsErrorKind.BUSY)
    await _run_until_cancelled(databases, sheets, clock)
    written = [call.at for call in sheets.writes() if call.sheet_id == first.sheet_id]
    assert len(written) == 1
    assert written[0] - start.timestamp() >= timedelta(minutes=1).total_seconds()


async def test_a_restart_mid_queue_loses_nothing(databases: Databases) -> None:
    start = datetime.now(UTC)
    sheets = FakeSheets()
    people = await _people_due(databases, sheets, MORE_THAN_A_MINUTES_WORTH, start)
    all_due = start + timedelta(seconds=1)
    # Stopped at the first wait for its turn: a minute's writes done, the rest still queued.
    stopped_at_first_wait = FakeClock(all_due, stop_at=all_due)
    await _run_until_cancelled(databases, sheets, stopped_at_first_wait)
    assert len(_batch_times(sheets)) == CALLS_PER_MINUTE
    restarted = FakeClock(stopped_at_first_wait.now, stop_at=start + RUN_FOR)
    await _run_until_cancelled(databases, sheets, restarted)
    assert [len(sheets.sheets[person.sheet_id].batches) for person in people] == [1] * len(people)
    assert await _queue_length(databases) == 0


async def test_a_second_loop_waits_while_another_holds_the_lock(databases: Databases) -> None:
    start = datetime.now(UTC)
    sheets = FakeSheets()
    await _people_due(databases, sheets, 1, start)
    async with databases.app.connect() as other_process:
        await other_process.scalar(select(func.pg_advisory_lock(QUEUE_LOCK_KEY)))
        clock = FakeClock(start, stop_at=start + timedelta(seconds=LOCK_RETRY_SECONDS * 3))
        await _run_until_cancelled(databases, sheets, clock)
        await other_process.scalar(select(func.pg_advisory_unlock(QUEUE_LOCK_KEY)))
    assert sheets.calls == []


async def test_a_refresh_queues_every_connected_sheet_40_a_minute(databases: Databases) -> None:
    sheets = FakeSheets()
    people = [await connect_person(databases.owner, sheets) for _ in range(3)]
    not_connected = uuid.uuid4()
    now = datetime.now(UTC)
    async with databases.owner.begin() as connection:
        await connection.execute(users.insert().values(user_id=not_connected, created_at=now))
    async with databases.app.begin() as connection:
        assert await queue_refresh(connection, now) == len(people)
    async with databases.owner.connect() as connection:
        found = await connection.execute(select(sheet_updates.c.user_id, sheet_updates.c.due_at))
        due = {row.user_id: row.due_at for row in found}
    assert not_connected not in due
    assert sorted(due.values()) == [now + index * SPREAD for index in range(len(people))]


async def test_the_loop_stops_cleanly_with_the_api(databases: Databases) -> None:
    sheets = FakeSheets()
    async with queue_running(databases.app, services_for(sheets)):
        for _ in range(SETTLE_TICKS):  # long enough for the loop to take its lock
            await asyncio.sleep(0)
    async with databases.app.connect() as connection:
        is_free = await connection.scalar(select(func.pg_try_advisory_lock(QUEUE_LOCK_KEY)))
        await connection.scalar(select(func.pg_advisory_unlock(QUEUE_LOCK_KEY)))
    assert is_free is True


async def test_a_person_deleted_while_google_is_down_does_not_stop_the_loop(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    start = datetime.now(UTC)
    clock = FakeClock(start, stop_at=start + RUN_FOR)
    sheets = DeletedMidWrite(clock, databases.owner)
    gone, other = await _people_due(databases, sheets, 2, start)
    sheets.gone = gone
    await _run_until_cancelled(databases, sheets, clock)
    assert len(sheets.sheets[other.sheet_id].batches) == 1
    assert await _queue_length(databases) == 0  # nothing kept for the deleted person
    assert "sheet update failed" not in caplog.text  # a deleted person isn't a failure


async def test_a_failure_that_cannot_be_recorded_is_logged_and_the_next_sheet_updated(
    databases: Databases, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    sheets = FakeSheets()
    broken, other = await _people_due(databases, sheets, 2, datetime.now(UTC))

    def render(view: SheetView) -> SheetParts:
        if view.summary_tab_id == sheets.sheets[broken.sheet_id].tabs[0].tab_id:
            raise ValueError
        return note_render(view)

    async def refuse_postpone(*_: object) -> None:
        raise RuntimeError

    monkeypatch.setattr("ava.sheet.queue.postpone", refuse_postpone)
    dealt_with = await drain_due(
        databases.app, services_for(sheets), render, lambda: datetime.now(UTC)
    )
    assert len(sheets.sheets[other.sheet_id].batches) == 1
    assert dealt_with == 1  # the broken row isn't counted, so the loop can idle
    assert "sheet update failed: ValueError" in caplog.text


async def test_a_database_error_restarts_the_loop_instead_of_ending_it(
    databases: Databases, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    start = datetime.now(UTC)
    clock = FakeClock(start, stop_at=start + RUN_FOR)
    sheets = FakeSheets(clock.seconds)
    [person] = await _people_due(databases, sheets, 1, start)
    real_due_now = getattr(queue, "_due_now")  # noqa: B009 (private: the query that fails)
    failures = ["Postgres restarting"]

    async def due_now_failing_once(engine: AsyncEngine, now: datetime) -> list[uuid.UUID]:
        if failures:
            raise OperationalError("select due rows", {}, OSError(failures.pop()))
        return await real_due_now(engine, now)

    monkeypatch.setattr(queue, "_due_now", due_now_failing_once)
    await _run_until_cancelled(databases, sheets, clock)
    assert len(sheets.sheets[person.sheet_id].batches) == 1
    assert "starting again" in caplog.text
