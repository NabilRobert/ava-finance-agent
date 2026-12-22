"""Password hashing has its own two threads (bug 64): a burst of sign-ins waits in that
pool's queue, and Ava's other thread work (writing a receipt, shrinking a photo) doesn't
wait behind it."""

import asyncio
import concurrent.futures
import os
import time

from ava.signin import passwords

# asyncio's own default pool size, as on the server.
DEFAULT_POOL = min(32, (os.cpu_count() or 1) + 4)
UNRELATED_WORK_WAIT_LIMIT_SECONDS = 0.1  # a hash takes about 20 ms; a stall took 200 ms+


async def test_a_burst_of_password_checks_does_not_hold_up_other_thread_work() -> None:
    loop = asyncio.get_running_loop()
    loop.set_default_executor(concurrent.futures.ThreadPoolExecutor(max_workers=DEFAULT_POOL))
    burst = [
        asyncio.create_task(passwords.password_matches(None, "a guess at it"))
        for _ in range(DEFAULT_POOL * 3)
    ]
    await asyncio.sleep(0.05)  # the burst is queued
    started = time.perf_counter()
    await asyncio.to_thread(lambda: None)  # stands for writing a receipt
    waited = time.perf_counter() - started
    await asyncio.gather(*burst)
    assert waited < UNRELATED_WORK_WAIT_LIMIT_SECONDS
