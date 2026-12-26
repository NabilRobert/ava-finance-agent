"""Tells the admin when the model provider refuses for spend or credit (D115).

Every question gets the same refusal while the account is out of credit, so the admin hears
once an hour at most, with the status code only: no question, no person, no error text. The
alert goes through the pipeline's admin alerts (Telegram, or the log when no token is set).
The hour is kept in memory, so a restart may send one more: that's fine for a heads-up.
The send runs as a background task, off the person's reply: Telegram's send can block for
up to its 60 s timeout, and the reply must not wait on it.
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
    # Sends still running. asyncio keeps only a weak reference to a task, so they're held
    # here until done, or one could be dropped mid-send.
    sending: set[asyncio.Task[None]] = field(default_factory=set[asyncio.Task[None]], init=False)

    def tell(self, status_code: int) -> None:
        """Starts the alert in the background unless one went within the hour."""
        now = self.clock()
        if self.last_sent is not None and now - self.last_sent < ALERT_EVERY_SECONDS:
            return
        self.last_sent = now
        task = asyncio.create_task(self._send(provider_limit_text(status_code)))
        self.sending.add(task)
        task.add_done_callback(self.sending.discard)

    async def _send(self, text: str) -> None:
        """A failed send is logged, never raised: no one is waiting on it."""
        try:
            # Telegram's send blocks; a worker thread keeps the event loop free.
            await asyncio.to_thread(self.alerts.send, text)
        except Exception as error:  # noqa: BLE001: any failure to alert is logged the same way
            log.warning("provider_limit_alert_not_sent error_type=%s", type(error).__name__)
