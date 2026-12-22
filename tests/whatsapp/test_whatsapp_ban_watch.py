"""The ban watch (W2): a stopped WAHA session alerts the admin once per 4 hours, and the
heartbeat stops while the session isn't working."""

import pytest

from pipeline.alerts import REPEAT_INTERVAL
from tests.conftest import Databases
from tests.support.whatsapp_fixtures import FakeWaha, gateway_for, status_event
from tests.support.whatsapp_talk import RecordedAlerts, talk
from whatsapp.ban_watch import BanWatch, SessionNotWorkingError, alert_text, session_check


async def test_a_failed_session_alerts_the_admin_once(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        await chat.send(status_event("FAILED"))
        await chat.send(status_event("FAILED"))
    assert chat.alerts.texts == [alert_text("FAILED")]


async def test_a_session_waiting_for_its_qr_code_alerts_the_admin(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        await chat.send(status_event("SCAN_QR_CODE"))
    assert chat.alerts.texts == [alert_text("SCAN_QR_CODE")]


async def test_a_working_session_alerts_nobody(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        await chat.send(status_event("WORKING"))
    assert chat.alerts.texts == []


def test_the_same_status_alerts_again_after_the_repeat_interval() -> None:
    now = [0.0]
    alerts = RecordedAlerts()
    watch = BanWatch(alerts, clock=lambda: now[0])
    watch.session_stopped("FAILED")
    now[0] = REPEAT_INTERVAL.total_seconds() - 1
    watch.session_stopped("FAILED")
    now[0] = REPEAT_INTERVAL.total_seconds()
    watch.session_stopped("FAILED")
    assert len(alerts.texts) == 2


def test_a_different_status_alerts_at_once() -> None:
    alerts = RecordedAlerts()
    watch = BanWatch(alerts, clock=lambda: 0.0)
    watch.session_stopped("FAILED")
    watch.session_stopped("STOPPED")
    assert alerts.texts == [alert_text("FAILED"), alert_text("STOPPED")]


async def test_the_heartbeat_check_passes_while_the_session_works() -> None:
    await session_check(gateway_for(FakeWaha(status="WORKING")))()


async def test_the_heartbeat_check_fails_while_the_session_is_logged_out() -> None:
    with pytest.raises(SessionNotWorkingError):
        await session_check(gateway_for(FakeWaha(status="SCAN_QR_CODE")))()
