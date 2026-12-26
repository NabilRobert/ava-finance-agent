"""One more try at an answer after a transient provider error (D115).

A 429 that isn't about credit, or a 500, 502, 503 or 504, is tried once more after a short
pause, inside the answer's own deadline, as a second generate step (attempt 2), so both
calls are timed, costed and counted against the spending cap. Never after any of the answer
has been shown, never for credit or any other error (request/provider_failure.py:
failure_kind), and never when the deadline couldn't fit the pause and a useful call.

The OpenAI client's own retries stay off (ask/models.py: MODEL_CLIENT_RETRIES): they ignored
the deadline and turned 12 s into about 40 s.
"""

import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from typing import Final

from ava.ask.deadline import Deadline
from ava.request.provider_failure import failure_kind
from ava.request.recording import StepFailedError

MODEL_ATTEMPTS: Final = 2  # the first call and one retry
RETRY_PAUSE_SECONDS: Final = 1.0  # long enough for a busy provider to catch its breath
# Below this, after the pause, a retry would only end in the deadline's timeout.
SECONDS_A_RETRY_NEEDS: Final = 5.0

type Attempt = Callable[[int], AsyncGenerator[str]]  # one try at the answer, given its number


async def with_one_retry(
    attempt: Attempt, shown: list[str], deadline: Deadline
) -> AsyncGenerator[str]:
    """The answer's words from the first try, or from a second one after a transient
    failure. `shown` is what the person has already been sent."""
    for number in range(1, MODEL_ATTEMPTS + 1):
        try:
            # Closed here, in this task, when the caller closes this one (bug 82).
            async with aclosing(attempt(number)) as words:
                async for piece in words:
                    yield piece
            return
        except StepFailedError as failure:
            if number == MODEL_ATTEMPTS or not _may_retry(failure, shown, deadline):
                raise
        await asyncio.sleep(RETRY_PAUSE_SECONDS)


def _may_retry(failure: StepFailedError, shown: list[str], deadline: Deadline) -> bool:
    if shown or failure_kind(failure.provider) != "transient":
        return False
    return deadline.left() >= RETRY_PAUSE_SECONDS + SECONDS_A_RETRY_NEEDS
