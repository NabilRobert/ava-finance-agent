"""wait_until: waits for something to happen, instead of sleeping a fixed time and hoping.

A fixed sleep is too short on a loaded machine (the test then checks the wrong moment)
and too long everywhere else. This polls a condition and fails, saying what it waited
for, if it isn't true in time.
"""

import asyncio
from collections.abc import Callable

POLL_SECONDS = 0.005
TIMEOUT_SECONDS = 2.0


async def wait_until(
    condition: Callable[[], bool], what: str, timeout_seconds: float = TIMEOUT_SECONDS
) -> None:
    loop = asyncio.get_running_loop()
    give_up_at = loop.time() + timeout_seconds
    while not condition():
        if loop.time() > give_up_at:
            raise AssertionError(f"waited {timeout_seconds} s for {what}, and it never happened")
        await asyncio.sleep(POLL_SECONDS)
