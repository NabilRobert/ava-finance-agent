"""Load shedding: a question that would wait past the speed bar is turned away at once.

Phase 4 ("What breaks at 10x"): when more questions arrive than the model can answer, a
question whose answer would land after the 15 s bar (N7) gets "busy, try again in a
minute" (refusal `overloaded`) instead of slowing everyone down. The limit comes from the
bar, not from a fixed queue length, so it adapts to how fast the model is right now.

The estimate: with `slots` answers running at once and `in_system` questions already
admitted, a new one finishes after about (in_system // slots + 1) answer times. A question
that finds a slot free is always admitted: the bar is about waiting, and only answers
that run keep the estimate current. The answer
time is the 75th percentile of the last answers measured here, so a few slow answers make
shedding start sooner. Each Ava process keeps its own count; v1 runs one.
"""

import asyncio
import statistics
import time
from collections import deque
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from pydantic_settings import BaseSettings, SettingsConfigDict

from ava.metadata.vocabulary import RefusalReason
from ava.request.gates import RefusedError

SPEED_BAR_SECONDS = 15.0  # N7: p95 time until the whole answer is shown
# Until enough answers are measured: gpt-5-mini's p50 whole answer at minimal effort (D15),
# the model before gpt-5.4-mini; recent answers replace it as they come.
FIRST_GUESS_SECONDS = 5.3
RECENT_ANSWERS = 50
QUARTILES = 4  # statistics.quantiles cut points: the last one is the 75th percentile


class LoadSettings(BaseSettings):
    """How many answers the model serves at once: a few for SumoPod, 1 for a laptop's Ollama."""

    model_config = SettingsConfigDict(env_prefix="AVA_", env_file=".env", extra="ignore")

    model_slots: int = 4


class LoadShedder:
    def __init__(
        self,
        slots: int = LoadSettings.model_fields["model_slots"].default,
        speed_bar_seconds: float = SPEED_BAR_SECONDS,
        first_guess_seconds: float = FIRST_GUESS_SECONDS,
    ) -> None:
        self.slots = slots
        self.speed_bar_seconds = speed_bar_seconds
        self.in_system = 0  # admitted and not yet finished, waiting or answering
        self.waiting = 0  # of those, parked for a model slot right now
        self._first_guess = first_guess_seconds
        self._recent: deque[float] = deque(maxlen=RECENT_ANSWERS)
        self.model_slots = asyncio.Semaphore(slots)

    def answer_seconds(self) -> float:
        """How long one answer takes now: the first guess until two answers are measured."""
        if len(self._recent) < 2:
            return self._first_guess
        return statistics.quantiles(self._recent, n=QUARTILES)[-1]

    def expected_seconds(self) -> float:
        """When a question admitted now would have its whole answer."""
        return (self.in_system // self.slots + 1) * self.answer_seconds()

    def admit(self) -> "Ticket":
        """A place in line, or RefusedError(overloaded) if the wait would miss the bar.

        A free model slot always admits: shedding is for questions that would queue. Without
        this, answers measured slower than the bar would refuse every question for ever, and
        a refused question never measures a new answer to bring the estimate back down."""
        has_free_slot = self.in_system < self.slots
        if not has_free_slot and self.expected_seconds() > self.speed_bar_seconds:
            raise RefusedError(RefusalReason.OVERLOADED)
        self.in_system += 1
        return Ticket(self)

    def record(self, seconds: float) -> None:
        self._recent.append(seconds)


class Ticket:
    """One admitted question's place in line. Released exactly once, however it ends."""

    def __init__(self, shedder: LoadShedder) -> None:
        self._shedder = shedder
        self.is_released = False

    @asynccontextmanager
    async def turn(self) -> AsyncGenerator[None]:
        """Waits for a free model slot, holds it for the answer, and measures the answer."""
        try:
            await self._wait_for_a_slot()
            try:
                began = time.perf_counter()
                yield
                self._shedder.record(time.perf_counter() - began)
            finally:
                self._shedder.model_slots.release()
        finally:
            self.release()

    async def _wait_for_a_slot(self) -> None:
        """Counted while parked, so a test can tell a question is waiting, not just started."""
        self._shedder.waiting += 1
        try:
            await self._shedder.model_slots.acquire()
        finally:
            self._shedder.waiting -= 1

    def release(self) -> None:
        if not self.is_released:
            self.is_released = True
            self._shedder.in_system -= 1

    def __del__(self) -> None:
        # A safety net: if a caller leaves between being admitted and the answer starting,
        # the stream never runs, and the place would otherwise be held for ever.
        self.release()
