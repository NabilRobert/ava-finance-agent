"""Stopping a model run partway, and what bounds one run (bug 82).

A caller can stop reading an answer between two words (a closed page, a dropped
connection). Python then closes the answer's generators, and the model run inside them
has to end in the same task: PydanticAI's stream holds an anyio cancel scope entered in
that task, and a close left to asyncio's generator clean-up would exit it in a task of its
own and cancel the caller instead. `stop_run` ends the run through PydanticAI's own
cancellation token, then closes its context and the word stream, all in the caller's task.
"""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack, suppress
from dataclasses import dataclass

from pydantic_ai import CancellationToken, RunCancelled
from pydantic_ai.usage import RunUsage

from ava.ask.deadline import Deadline
from ava.request.recording import StepFailedError


@dataclass(frozen=True)
class RunControls:
    """What bounds one model run: its deadline, the usage it adds to (kept even when the run
    fails, for the spending cap), and the token that cancels it (bug 82)."""

    deadline: Deadline
    spent: RunUsage
    cancel: CancellationToken


async def stop_run(
    cancel: CancellationToken,
    deltas: AsyncGenerator[str],
    stack: AsyncExitStack,
    opener: asyncio.Task[object] | None,
) -> None:
    """The caller stopped reading between two words (bug 82). The run is cancelled with
    PydanticAI's own token and ends here, in this task: thrown into PydanticAI's stream,
    the close would leave its cancel scope to asyncio, which exits it in another task
    and cancels the caller."""
    if asyncio.current_task() is not opener:
        # A stream dropped without a close reaches here from asyncio's generator clean-up,
        # in a task of its own (bug 83). Cancelling or leaving the run from there would
        # cancel the task that opened it, so the run is let go as it is.
        stack.pop_all()
        return
    cancel.cancel()
    # The token cancels the run inside PydanticAI's own scope; leaving the run's context
    # turns that into RunCancelled, the expected end here. The word stream closes after.
    with suppress(RunCancelled):
        await stack.aclose()
    with suppress(RunCancelled, StepFailedError):
        await deltas.aclose()
