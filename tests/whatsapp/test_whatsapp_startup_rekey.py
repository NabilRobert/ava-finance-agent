"""The service's startup clean-up of number-keyed rows (bug 125, bug hunts 115 and 118): it
waits for WAHA's session, asks about due numbers a few seconds apart, re-keys what WAHA
names, leaves and flags a row whose number is another account's, logs counts and Yosan ids
only, and never raises or holds replies."""

import asyncio
import uuid
from collections.abc import Mapping, Sequence

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from ava_client import AvaClient
from ava_client.whatsapp import RekeyJson, WhatsApp
from whatsapp.startup_rekey import (
    MAX_LOOKUPS_PER_START,
    SECONDS_BETWEEN_LOOKUPS,
    WORKING_CHECKS,
    rekey_at_startup,
)

from ..conftest import Databases
from ..support.ava_client import CALLER_KEY
from ..support.whatsapp_fixtures import FakeWaha, gateway_for
from ..support.whatsapp_people import connect_directly, ready_person, whatsapp_id_of
from ..support.whatsapp_talk import RecordedAlerts, Talk, talk

PHONE = "628990000044"  # placeholder numbers, as elsewhere in the tests
OTHER_PHONE = "628990000045"
NUMBER_ID = f"{PHONE}@c.us"
LID = "444000777@lid"
ERROR_TEXT = "a message that names 628990000044"
LIFESPAN_WAIT_SECONDS = 5.0
POLL_SECONDS = 0.02
REKEY_LOG = "whatsapp.startup_rekey"  # its own lines: httpx logs URLs in tests only


async def _by_number(engine: AsyncEngine, phone: str = PHONE, telegram: int = 1) -> uuid.UUID:
    person = await ready_person(engine, telegram_user_id=telegram, username=f"u{telegram}")
    await connect_directly(engine, person, f"{phone}@c.us", phone=phone)
    return person


def _ava(chat: Talk) -> WhatsApp:
    return WhatsApp(AvaClient(chat.ava, CALLER_KEY, "whatsapp"))


async def _run(chat: Talk, waha: FakeWaha | None = None) -> "_Sleeps":
    """One start's clean-up against the test database; the pauses it took."""
    used = waha or chat.waha
    sleeps = _Sleeps(used)
    await rekey_at_startup(gateway_for(used), _ava(chat), chat.alerts, sleeps)
    return sleeps


class _Sleeps:
    """A stand-in for asyncio.sleep that keeps the pauses, and may change WAHA's status."""

    def __init__(self, waha: FakeWaha, status_after: str | None = None) -> None:
        self.waha, self.status_after = waha, status_after
        self.seconds: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.seconds.append(seconds)
        if self.status_after is not None:
            self.waha.status = self.status_after


class _FailingAva:
    async def number_phones(self) -> list[str]:
        raise httpx.ConnectError(ERROR_TEXT)

    async def rekey_numbers(
        self, lids: Mapping[str, str | None], failed: Sequence[str]
    ) -> RekeyJson:
        raise AssertionError(f"never reached, yet given {len(lids) + len(failed)} numbers")


class _NoRows:
    def __init__(self) -> None:
        self.asked = 0

    async def number_phones(self) -> list[str]:
        self.asked += 1
        return []

    async def rekey_numbers(
        self, lids: Mapping[str, str | None], failed: Sequence[str]
    ) -> RekeyJson:
        raise AssertionError(f"nothing to re-key, yet given {len(lids) + len(failed)} numbers")


async def test_a_row_waha_names_moves_onto_its_lid_and_only_counts_are_logged(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    person = await _by_number(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.pairs.append((LID, PHONE))
        with caplog.at_level("WARNING", logger=REKEY_LOG):
            await _run(chat)
    assert await whatsapp_id_of(databases.app, person) == LID
    assert "whatsapp_startup_rekey rekeyed=1 no_lid=0 taken=0 shared_lid=0" in caplog.text
    assert PHONE not in caplog.text and LID not in caplog.text


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(200, content=b"null"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"lid": "garbage"}),
        httpx.Response(200, json={"lid": "1" * 51 + "@lid"}),  # past Ava's 50 characters
        httpx.Response(500),
    ],
    ids=["null", "list", "not-a-lid", "lid-ava-refuses", "500"],
)
async def test_an_odd_answer_for_one_number_fails_only_that_row(
    databases: Databases, caplog: pytest.LogCaptureFixture, answer: httpx.Response
) -> None:
    moved = await _by_number(databases.app)
    odd = await _by_number(databases.app, OTHER_PHONE, telegram=2)
    async with talk(databases.app) as chat:
        chat.waha.pairs.append((LID, PHONE))
        chat.waha.odd_answers[OTHER_PHONE] = answer
        with caplog.at_level("WARNING", logger=REKEY_LOG):
            await _run(chat)
    assert await whatsapp_id_of(databases.app, moved) == LID
    assert await whatsapp_id_of(databases.app, odd) == f"{OTHER_PHONE}@c.us"
    assert "rekeyed=1 no_lid=0 taken=0 shared_lid=0 lookup_failed=1" in caplog.text


async def test_a_whatsapp_only_person_whose_lid_comes_without_a_phone_keeps_their_account(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    """Bug hunt 118's blocker. Their row is <number>@c.us; their LID reaches Yosan before
    WAHA names its phone, so "setuju" can't find the row and a second account opens (D71's
    residual). Once WAHA pairs them, the re-key finds the LID on that second account: the
    first keeps its row, and the admin is told once, with both Yosan ids."""
    first = await ready_person(databases.app, telegram_user_id=None, username=None)
    await connect_directly(databases.app, first, NUMBER_ID, phone=PHONE)
    async with talk(databases.app) as chat:
        await chat.say(LID, "halo")  # no pairing yet: WAHA names no phone for the LID
        await chat.say(LID, "setuju")
        [second] = chat.newcomers.told
        chat.waha.pairs.append((LID, PHONE))
        with caplog.at_level("WARNING"):
            await _run(chat)
            await _run(chat)  # a second start tells the admin nothing new
        alerts = chat.alerts.texts
    assert await whatsapp_id_of(databases.app, first) == NUMBER_ID
    assert len(alerts) == 1 and f"{first} -> {second}" in alerts[0]
    assert f"user_id={first} blocking_user_id={second}" in caplog.text
    assert PHONE not in caplog.text and LID not in caplog.text


async def test_lookups_are_paced_and_capped_per_start(databases: Databases) -> None:
    rows = MAX_LOOKUPS_PER_START + 2
    for index in range(rows):
        await _by_number(databases.app, f"6289900{index:05d}", telegram=100 + index)
    async with talk(databases.app) as chat:
        sleeps = await _run(chat)
        asked_first = chat.waha.lookups
        await _run(chat)
    assert asked_first == MAX_LOOKUPS_PER_START
    assert sleeps.seconds == [SECONDS_BETWEEN_LOOKUPS] * (MAX_LOOKUPS_PER_START - 1)
    assert chat.waha.lookups - asked_first == rows - MAX_LOOKUPS_PER_START  # the rest next


async def test_a_number_waha_knows_no_lid_for_is_not_asked_again_the_next_start(
    databases: Databases,
) -> None:
    await _by_number(databases.app)
    async with talk(databases.app) as chat:
        await _run(chat)
        await _run(chat)
    assert chat.waha.lookups == 1


async def test_a_number_waha_fails_on_is_asked_again_the_next_start(
    databases: Databases,
) -> None:
    person = await _by_number(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.is_lookup_down = True
        await _run(chat)
        chat.waha.is_lookup_down = False
        chat.waha.pairs.append((LID, PHONE))
        await _run(chat)
    assert await whatsapp_id_of(databases.app, person) == LID


async def test_it_waits_for_waha_to_be_working_before_asking_ava() -> None:
    waha = FakeWaha(status="STARTING")
    sleeps, rows = _Sleeps(waha, status_after="WORKING"), _NoRows()
    await rekey_at_startup(gateway_for(waha), rows, RecordedAlerts(), sleeps)
    assert (len(sleeps.seconds), rows.asked) == (1, 1)


async def test_it_gives_up_when_waha_never_works_and_says_so(
    caplog: pytest.LogCaptureFixture,
) -> None:
    waha = FakeWaha(status="SCAN_QR_CODE")
    sleeps, rows = _Sleeps(waha), _NoRows()
    await rekey_at_startup(gateway_for(waha), rows, RecordedAlerts(), sleeps)
    assert (len(sleeps.seconds), rows.asked) == (WORKING_CHECKS, 0)
    assert "whatsapp_startup_rekey_skipped" in caplog.text


async def test_a_failure_logs_only_the_error_type_and_never_raises(
    caplog: pytest.LogCaptureFixture,
) -> None:
    waha = FakeWaha()
    await rekey_at_startup(gateway_for(waha), _FailingAva(), RecordedAlerts(), _Sleeps(waha))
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
