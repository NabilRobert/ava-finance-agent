"""The ban watch (W2): tell the admin when WAHA's session stops working.

WhatsApp can disable the number at any time. WAHA reports it two ways, and both are watched:
- a `session.status` webhook of FAILED, STOPPED or SCAN_QR_CODE (a ban, a logout, a
  protocol change) sends the admin one alert through Yosan's alerts path
  (pipeline/alerts.py: the admin's Telegram, or the log without a token), at most once per
  status every 4 hours, as Alertmanager repeats;
- the service's heartbeat (ava/telemetry.py) checks WAHA's session is WORKING, so a WAHA that
  died without a word stops the heartbeats, and the watcher alerts on that (D26).

The ban plan's next steps (email the WhatsApp people, switch to the spare SIM) are the
admin's, in docs/deploy.md.
"""

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from pipeline.alerts import REPEAT_INTERVAL, Alerts
from whatsapp.gateway import Gateway

WORKING = "WORKING"


def alert_text(status: str) -> str:
    return (
        f"Yosan's WhatsApp stopped: WAHA's session is {status}. Perhaps a ban or a logout. "
        "Telegram and the web still work. Check the phone, then relink or switch to the spare "
        "SIM (docs/deploy.md, WhatsApp)."
    )


@dataclass
class BanWatch:
    alerts: Alerts
    clock: Callable[[], float] = time.monotonic
    _last_sent: dict[str, float] = field(default_factory=dict[str, float])

    def session_stopped(self, status: str) -> bool:
        """Alerts unless the same status was alerted within the repeat interval; True if sent."""
        now, last = self.clock(), self._last_sent.get(status)
        if last is not None and now - last < REPEAT_INTERVAL.total_seconds():
            return False
        self._last_sent[status] = now
        self.alerts.send(alert_text(status))
        return True


class SessionNotWorkingError(Exception):
    """WAHA answered, but its session isn't WORKING: the heartbeat is skipped."""


def session_check(gateway: Gateway) -> Callable[[], Awaitable[None]]:
    """The heartbeat's check: healthy only while WAHA's session works."""

    async def check() -> None:
        status = await gateway.session_status()
        if status != WORKING:
            raise SessionNotWorkingError(status)

    return check
