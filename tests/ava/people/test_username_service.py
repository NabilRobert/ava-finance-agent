"""Saving and checking a username (src/ava/people/username_service.py, D144): each outcome,
two saves at once, the change limit, the old Telegram button, the suggestions, and who must
set one before the web opens."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update

from ava.content.tables import users
from ava.content.username_tables import username_changes
from ava.metadata.vocabulary import ApprovalStatus
from ava.people.username_service import (
    CHANGE_WINDOW,
    CHANGES_ALLOWED,
    Saved,
    check_username,
    save_username,
    suggested_username,
    username_need,
)

from ...conftest import Databases
from ...support.ava_client import add_person

NOW = datetime.now(UTC)


def _fresh() -> str:
    """A username no other test uses."""
    return f"u{uuid.uuid4().hex[:12]}"


async def _save(
    databases: Databases, user_id: uuid.UUID, typed: str, *, at: datetime = NOW, unset: bool = False
) -> Saved:
    async with databases.app.begin() as connection:
        return await save_username(connection, user_id, typed, at, only_if_unset=unset)


async def _set_row(databases: Databases, user_id: uuid.UUID, **values: object) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(update(users).where(users.c.user_id == user_id).values(values))


async def test_a_first_username_is_set_and_uses_no_change(databases: Databases) -> None:
    user_id, name = await add_person(databases.app), _fresh()
    saved = await _save(databases, user_id, f"  @{name.upper()} ")
    async with databases.app.connect() as connection:
        changes = await connection.scalar(
            select(func.count()).where(username_changes.c.user_id == user_id)
        )
    assert (saved.outcome, saved.username, changes) == ("set", name, 0)


async def test_saving_the_same_username_again_changes_nothing(databases: Databases) -> None:
    user_id, name = await add_person(databases.app), _fresh()
    await _save(databases, user_id, name)
    assert (await _save(databases, user_id, name)).outcome == "same"


async def test_a_taken_username_comes_back_with_a_free_suggestion(databases: Databases) -> None:
    first, second, name = await add_person(databases.app), await add_person(databases.app), _fresh()
    await _save(databases, first, name)
    saved = await _save(databases, second, name)
    assert (saved.outcome, saved.suggestion) == ("taken", f"{name}2")


async def test_two_people_saving_one_name_at_once_end_in_set_and_taken(
    databases: Databases,
) -> None:
    first, second, name = await add_person(databases.app), await add_person(databases.app), _fresh()
    saves = await asyncio.gather(_save(databases, first, name), _save(databases, second, name))
    assert sorted(saved.outcome for saved in saves) == ["set", "taken"]


async def test_a_fourth_change_in_30_days_waits_for_the_first_to_age(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    await _save(databases, user_id, _fresh())
    first_change = NOW - timedelta(days=10)
    for step in range(CHANGES_ALLOWED):
        await _save(databases, user_id, _fresh(), at=first_change + timedelta(days=step))
    saved = await _save(databases, user_id, _fresh())
    assert (saved.outcome, saved.next_change_on) == (
        "change_limit",
        (first_change + CHANGE_WINDOW).date(),
    )


async def test_two_changes_at_once_cannot_pass_the_limit(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    await _save(databases, user_id, _fresh())
    for _ in range(CHANGES_ALLOWED - 1):
        await _save(databases, user_id, _fresh())
    saves = await asyncio.gather(
        _save(databases, user_id, _fresh()), _save(databases, user_id, _fresh())
    )
    assert sorted(saved.outcome for saved in saves) == ["change_limit", "set"]


async def test_an_old_button_never_changes_a_set_username(databases: Databases) -> None:
    user_id, name = await add_person(databases.app), _fresh()
    await _save(databases, user_id, name)
    saved = await _save(databases, user_id, _fresh(), unset=True)
    assert (saved.outcome, saved.username) == ("already_set", name)


async def test_a_link_or_a_line_break_is_refused_with_a_suggestion(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    for typed in ("t.me/citra", "citra\nwulan"):
        saved = await _save(databases, user_id, typed)
        assert (saved.outcome, saved.problem, saved.username) == ("invalid", "bad_characters", None)
        assert saved.suggestion is not None


async def test_the_suggestion_starts_from_their_telegram_username(databases: Databases) -> None:
    user_id, name = await add_person(databases.app), _fresh()
    await _set_row(databases, user_id, username=name.capitalize(), display_name="Citra")
    async with databases.app.connect() as connection:
        assert await suggested_username(connection, user_id) == name


async def test_without_a_telegram_username_the_suggestion_uses_their_name(
    databases: Databases,
) -> None:
    user_id, word = await add_person(databases.app), _fresh()
    await _set_row(databases, user_id, display_name=f"{word} Wulan")
    async with databases.app.connect() as connection:
        assert await suggested_username(connection, user_id) == f"{word}wulan"


async def test_a_name_that_fits_no_rule_falls_back_to_orang(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    await _set_row(databases, user_id, display_name="Ña", username="yosan_admin")
    async with databases.app.connect() as connection:
        assert (await suggested_username(connection, user_id)).startswith("orang")


async def test_a_suggestion_never_names_a_refused_word(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with databases.app.connect() as connection:
        checked = await check_username(connection, user_id, "admin")
    assert (checked.outcome, checked.problem) == ("invalid", "refused")
    assert checked.suggestion is not None and "admin" not in checked.suggestion


async def test_only_someone_let_in_and_not_frozen_without_one_must_set_it(
    databases: Databases,
) -> None:
    asked, named, frozen, waiting = [await add_person(databases.app) for _ in range(4)]
    await _save(databases, named, _fresh())
    await _set_row(databases, frozen, frozen_at=NOW)
    await _set_row(databases, waiting, approval_status=ApprovalStatus.PENDING)
    async with databases.app.connect() as connection:
        needs = [
            (await username_need(connection, user_id)).is_needed
            for user_id in (asked, named, frozen, waiting)
        ]
    assert needs == [True, False, False, False]


async def test_a_long_taken_name_never_gets_a_cut_name_that_is_taken_too(
    databases: Databases,
) -> None:
    long_name = f"l{uuid.uuid4().hex[:18]}z"  # 20 characters, so the number cuts the z
    first, second, asking = [await add_person(databases.app) for _ in range(3)]
    await _save(databases, first, long_name)
    await _save(databases, second, f"{long_name[:19]}2")
    async with databases.app.connect() as connection:
        checked = await check_username(connection, asking, long_name)
    assert checked.suggestion == f"{long_name[:19]}3"


async def test_the_next_change_day_is_on_the_persons_own_clock(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    await _set_row(databases, user_id, time_zone="Asia/Jakarta")
    await _save(databases, user_id, _fresh())
    # 20:00 UTC is 03:00 the next day in WIB.
    first_change = (NOW - timedelta(days=10)).replace(hour=20, minute=0)
    for step in range(CHANGES_ALLOWED):
        await _save(databases, user_id, _fresh(), at=first_change + timedelta(minutes=step))
    saved = await _save(databases, user_id, _fresh())
    assert saved.next_change_on == (first_change + CHANGE_WINDOW).date() + timedelta(days=1)
