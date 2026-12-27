"""The "typing…" sign while Ask writes an answer (D116).

WhatsApp can't show an answer growing as Telegram does (D69), so the chat shows "typing…" from
when the question goes to Ask until the answer is ready. The sign is decoration, so it never
holds up the answer:
- each call to the gateway is tried once and given TYPING_CALL_SECONDS, then dropped;
- a failure is logged by its type alone: no chat id, no text;
- once a call fails, the sign is left to fade by itself for this answer, and no stop is sent,
  because a stop to a WAHA that just failed would only make the answer wait.

The sign always ends when the answer is ready: on an answer, a refusal, an error or a
cancelled task. It ends before the reply waits for room in the reply pace (D116): renewing a
presence while Yosan holds messages back would add traffic to WhatsApp exactly when the pace
says it's busy.

WAHA's docs give the sign no lifetime and say nothing about renewing it. WhatsApp's own apps
drop a "typing" presence that isn't renewed after about 25 seconds (not checked against a live
WAHA), so it is renewed every TYPING_RENEW_SECONDS while the answer is being written.
"""

import asyncio
import logging
from collections.abc import AsyncGenerator, Awaitable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Final

from whatsapp.gateway import Gateway

log: Final = logging.getLogger(__name__)

TYPING_RENEW_SECONDS: Final = 10.0  # well inside the sign's ~25 s, at most 6 calls an answer
TYPING_CALL_SECONDS: Final = 2.0  # a healthy WAHA answers in milliseconds


@asynccontextmanager
async def typing_in(gateway: Gateway, chat_id: str) -> AsyncGenerator[None]:
    """Shows "typing…" in the chat while the block runs, and ends it however the block ends."""
    sign = _Sign(gateway, chat_id)
    keeping = asyncio.create_task(sign.keep_shown())
    try:
        yield
    finally:
        keeping.cancel()
        # Waited for, so a start still in flight can't land after the stop. asyncio.wait
        # doesn't raise the task's own CancelledError, which isn't this block's to swallow.
        await asyncio.wait({keeping})
        if sign.is_shown:
            await _quietly(gateway.stop_typing(chat_id))


@dataclass
class _Sign:
    gateway: Gateway
    chat_id: str
    # True from the first start sent until a call fails: then the sign fades by itself.
    is_shown: bool = False

    async def keep_shown(self) -> None:
        """Starts the sign, then renews it until cancelled; stops trying after a failure."""
        while True:
            self.is_shown = True  # sent or being sent: the end must stop it
            if not await _quietly(self.gateway.start_typing(self.chat_id)):
                self.is_shown = False
                return
            await asyncio.sleep(TYPING_RENEW_SECONDS)


async def _quietly(call: Awaitable[None]) -> bool:
    """True when the call worked; False, logged by its type only, when it failed or hung."""
    try:
        async with asyncio.timeout(TYPING_CALL_SECONDS):
            await call
    except Exception as error:  # any failure is decoration lost, logged the same way
        log.warning("whatsapp_typing_failed error_type=%s", type(error).__name__)
        return False
    return True
