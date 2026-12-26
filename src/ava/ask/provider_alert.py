"""Tells the admin when the model provider refuses for spend or credit (D115).

Every question gets the same refusal while the account is out of credit, so the admin hears
once an hour at most, with the status code only: no question, no person, no error text. The
alert goes through the pipeline's admin alerts (Telegram, or the log when no token is set).
The hour is kept in memory, so a restart may send one more: that's fine for a heads-up.
"""

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

from pipeline.alerts import Alerts

ALERT_EVERY_SECONDS: Final = 3600.0
log = logging.getLogger(__name__)


def provider_limit_text(status_code: int) -> str:
    return (
        f"⚠️ Yosan's model provider refused a question for spend or credit (HTTP "
        f"{status_code}). Questions get the 'resting' reply until the account is topped up."
    )


@dataclass
class ProviderLimitAlert:
    alerts: Alerts
    clock: Callable[[], float] = time.monotonic
    # When the last alert went; None: none yet since the start.
    last_sent: float | None = field(default=None, init=False)

    async def tell(self, status_code: int) -> None:
        """Sends the alert unless one went within the hour. A failed send is logged, never
        raised: the person's reply must not wait on the admin's."""
        now = self.clock()
        if self.last_sent is not None and now - self.last_sent < ALERT_EVERY_SECONDS:
            return
        self.last_sent = now
        try:
            # Telegram's send blocks; a worker thread keeps the answer's event loop free.
            await asyncio.to_thread(self.alerts.send, provider_limit_text(status_code))
        except Exception as error:  # noqa: BLE001: any failure to alert is logged the same way
            log.warning("provider_limit_alert_not_sent error_type=%s", type(error).__name__)
