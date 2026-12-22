"""One deadline for a whole answer, however the model spends its time.

The model client's timeout only fires when no bytes arrive. A model that keeps sending
(thinking, calling tools again and again, or looping on words, as a small local model can)
would hold its answer, and the model slot, for ever. The local benchmark hung this way.
These helpers bound each wait by the time left, so the answer fails as a timeout instead.

`asyncio.timeout` can't be used around the stream: the answer is an async generator, and a
timeout that fires while it is paused at `yield` would cancel the caller's code instead.
"""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable

from ava.metadata.vocabulary import ErrorType
from ava.request.recording import StepFailedError


class Deadline:
    def __init__(self, seconds: float) -> None:
        self._at = asyncio.get_running_loop().time() + seconds

    def left(self) -> float:
        """Seconds left; a timeout step failure once none are."""
        remaining = self._at - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise StepFailedError(ErrorType.TIMEOUT)
        return remaining

    async def wait[T](self, awaitable: Awaitable[T]) -> T:
        try:
            return await asyncio.wait_for(awaitable, self.left())
        except TimeoutError as error:
            raise StepFailedError(ErrorType.TIMEOUT) from error

    async def each[T](self, items: AsyncIterator[T]) -> AsyncGenerator[T]:
        """The items, each waited for only as long as the deadline allows. Closing this
        closes `items` too, in the same task, so a stream stopped between two items never
        waits for asyncio to close it elsewhere (bug 82)."""
        try:
            while True:
                try:
                    item = await self.wait(anext(items))
                except StopAsyncIteration:
                    return
                yield item
        finally:
            if isinstance(items, AsyncGenerator):
                await items.aclose()
