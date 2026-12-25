"""The startup run's side of the re-key (bug hunt 118), behind Ava's number-rows routes:
a row left because another account has its LID is flagged once with both Yosan ids, a
number WAHA answered for waits a day, one the service didn't reach waits uncounted, and a
database error never carries a number or LID into a log or an answer."""

from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.api import whatsapp_rekey
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.whatsapp.number_rows import BlockedRow
from ava.whatsapp.rekey import RekeyResult, number_phones, rekey_known_lids

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.whatsapp_people import connect_directly, ready_person, whatsapp_id_of
from ..support.whatsapp_talk import talk
from .test_whatsapp_rekey_numbers import (
    LID,
    NUMBER_ID,
    PHONE,
    _by_number,  # pyright: ignore[reportPrivateUsage]
)


async def _startup_rekey(
    engine: AsyncEngine, lids: dict[str, str | None]
) -> tuple[RekeyResult, list[BlockedRow]]:
    async with engine.begin() as connection:
        return await rekey_known_lids(connection, lids, [], datetime.now(UTC))


async def _forget_asked(engine: AsyncEngine) -> None:
    """As if a day has passed: every row is due a lookup again."""
    async with engine.begin() as connection:
        await connection.execute(update(whatsapp_accounts).values(lid_asked_at=None))


async def test_a_blocked_row_is_logged_with_both_yosan_ids_and_flagged_once(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    person = await _by_number(databases.app)
    other = await ready_person(databases.app, telegram_user_id=2, username="tamu")
    await connect_directly(databases.app, other, LID, phone="628990000099")
    with caplog.at_level("WARNING", logger="ava.whatsapp.number_rows"):
        _, first = await _startup_rekey(databases.app, {PHONE: LID})
        await _forget_asked(databases.app)
        _, second = await _startup_rekey(databases.app, {PHONE: LID})
    assert [(row.user_id, row.blocking_user_id) for row in first] == [(person, other)]
    assert second == []  # the admin is told once per row
    assert f"user_id={person} blocking_user_id={other}" in caplog.text
    assert PHONE not in caplog.text and LID not in caplog.text


async def test_rows_waha_answered_for_wait_a_day_and_failed_ones_do_not(
    databases: Databases,
) -> None:
    await _by_number(databases.app)
    failed = await ready_person(databases.app, telegram_user_id=3, username="baru")
    await connect_directly(databases.app, failed, "628990000097@c.us", phone="628990000097")
    async with databases.app.begin() as connection:
        await rekey_known_lids(connection, {PHONE: None}, ["628990000097"], datetime.now(UTC))
        due = await number_phones(connection, datetime.now(UTC))
        tomorrow = await number_phones(connection, datetime.now(UTC) + timedelta(days=1, hours=1))
    assert due == ["628990000097"]
    assert sorted(tomorrow) == sorted(["628990000097", PHONE])


async def test_a_number_the_service_did_not_mention_is_left_uncounted(
    databases: Databases,
) -> None:
    """Past the service's cap for one start: left for a later start, not counted failed."""
    person = await _by_number(databases.app)
    result, _ = await _startup_rekey(databases.app, {})
    assert result.outcomes == Counter()
    assert await whatsapp_id_of(databases.app, person) == NUMBER_ID


async def test_a_database_error_in_the_rekey_route_answers_503_and_logs_its_type_only(
    databases: Databases, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The engine's error carries the statement's parameters, a number and a LID here: the
    route never lets them reach a log or the answer."""

    async def refused(*_args: object) -> tuple[RekeyResult, list[BlockedRow]]:
        raise OperationalError(
            "UPDATE whatsapp_accounts", {"lid": LID, "phone": PHONE}, Exception(PHONE)
        )

    monkeypatch.setattr(whatsapp_rekey, "rekey_known_lids", refused)
    async with talk(databases.app) as chat:
        with caplog.at_level("WARNING"):
            response = await chat.ava.post(
                "/v1/whatsapp/number-rows/rekeys", json={"lids": {PHONE: LID}}, headers=headers()
            )
    assert response.status_code == 503
    assert "whatsapp_rekey_database_error error_type=OperationalError" in caplog.text
    assert PHONE not in caplog.text + response.text and LID not in caplog.text + response.text
