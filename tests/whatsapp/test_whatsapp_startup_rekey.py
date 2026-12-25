"""The service's startup clean-up of number-keyed rows (bug 125, bug hunt 115): it waits for
WAHA's session, re-keys what WAHA names, logs counts only, and never raises or holds replies."""

import asyncio
import uuid
from collections.abc import Mapping

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from ava_client import AvaClient
from ava_client.whatsapp import WhatsApp
from whatsapp.startup_rekey import WORKING_CHECKS, rekey_at_startup

from ..conftest import Databases
from ..support.ava_client import CALLER_KEY
from ..support.whatsapp_fixtures import FakeWaha, gateway_for
from ..support.whatsapp_people import connect_directly, ready_person, whatsapp_id_of
from ..support.whatsapp_talk import Talk, talk

PHONE = "628990000044"  # a placeholder number, as elsewhere in the tests
NUMBER_ID = f"{PHONE}@c.us"
LID = "444000777@lid"
ERROR_TEXT = "a message that names 628990000044"
LIFESPAN_WAIT_SECONDS = 5.0
REKEY_LOG = "whatsapp.startup_rekey"  # its own lines: httpx logs URLs in tests only
POLL_SECONDS = 0.02


async def _by_number(engine: AsyncEngine) -> uuid.UUID:
    person = await ready_person(engine)
    await connect_directly(engine, person, NUMBER_ID, phone=PHONE)
    return person


def _ava(chat: Talk) -> WhatsApp:
    return WhatsApp(AvaClient(chat.ava, CALLER_KEY, "whatsapp"))


class _Sleeps:
    """A stand-in for asyncio.sleep that counts, and may change WAHA's status meanwhile."""

    def __init__(self, waha: FakeWaha, status_after: str | None = None) -> None:
        self.waha, self.status_after, self.count = waha, status_after, 0

    async def __call__(self, _seconds: float) -> None:
        self.count += 1
        if self.status_after is not None:
            self.waha.status = self.status_after


class _FailingAva:
    async def number_phones(self) -> list[str]:
        raise httpx.ConnectError(ERROR_TEXT)

    async def rekey_numbers(self, lids: Mapping[str, str | None]) -> dict[str, int]:
        raise AssertionError(f"never reached, yet given {len(lids)} numbers")


class _NoRows:
    def __init__(self) -> None:
        self.asked = 0

    async def number_phones(self) -> list[str]:
        self.asked += 1
        return []

    async def rekey_numbers(self, lids: Mapping[str, str | None]) -> dict[str, int]:
        raise AssertionError(f"nothing to re-key, yet given {len(lids)} numbers")


async def test_a_row_waha_names_moves_onto_its_lid_and_only_counts_are_logged(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    person = await _by_number(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.pairs.append((LID, PHONE))
        with caplog.at_level("WARNING", logger=REKEY_LOG):
            await rekey_at_startup(gateway_for(chat.waha), _ava(chat), _Sleeps(chat.waha))
    assert await whatsapp_id_of(databases.app, person) == LID
    assert (
        "whatsapp_startup_rekey rekeyed=1 no_lid=0 taken=0 shared_lid=0 lookup_failed=0"
        in caplog.text
    )
    assert PHONE not in caplog.text and LID not in caplog.text


async def test_a_number_waha_fails_on_is_counted_and_left_for_the_next_start(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    person = await _by_number(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.is_lookup_down = True
        with caplog.at_level("WARNING", logger=REKEY_LOG):
            await rekey_at_startup(gateway_for(chat.waha), _ava(chat), _Sleeps(chat.waha))
    assert await whatsapp_id_of(databases.app, person) == NUMBER_ID
    assert (
        "whatsapp_startup_rekey rekeyed=0 no_lid=0 taken=0 shared_lid=0 lookup_failed=1"
        in caplog.text
    )


async def test_it_waits_for_waha_to_be_working_before_asking_ava() -> None:
    waha = FakeWaha(status="STARTING")
    sleeps, rows = _Sleeps(waha, status_after="WORKING"), _NoRows()
    await rekey_at_startup(gateway_for(waha), rows, sleeps)
    assert (sleeps.count, rows.asked) == (1, 1)


async def test_it_gives_up_when_waha_never_works_and_says_so(
    caplog: pytest.LogCaptureFixture,
) -> None:
    waha = FakeWaha(status="SCAN_QR_CODE")
    sleeps, rows = _Sleeps(waha), _NoRows()
    await rekey_at_startup(gateway_for(waha), rows, sleeps)
    assert (sleeps.count, rows.asked) == (WORKING_CHECKS, 0)
    assert "whatsapp_startup_rekey_skipped" in caplog.text


async def test_a_failure_logs_only_the_error_type_and_never_raises(
    caplog: pytest.LogCaptureFixture,
) -> None:
    waha = FakeWaha()
    await rekey_at_startup(gateway_for(waha), _FailingAva(), _Sleeps(waha))
    assert "whatsapp_startup_rekey_failed error_type=ConnectError" in caplog.text
    assert ERROR_TEXT not in caplog.text


async def test_the_service_runs_it_in_the_background_when_it_starts(
    databases: Databases,
) -> None:
    person = await _by_number(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.pairs.append((LID, PHONE))
        assert chat.service_app is not None
        async with chat.service_app.router.lifespan_context(chat.service_app):
            async with asyncio.timeout(LIFESPAN_WAIT_SECONDS):
                while await whatsapp_id_of(databases.app, person) != LID:
                    await asyncio.sleep(POLL_SECONDS)
