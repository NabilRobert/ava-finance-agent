"""The bot's traces (D2): a span per Telegram update, carried into Ava's API, and a heartbeat.

- `UpdateTracing`: one root span per update the bot receives, with its kind (`message`,
  `callback_query`) and whether a handler took it; an exception marks it as an error.
- `inject_trace_context`: an httpx request hook that sends the current trace to Ava, so an
  update and the Ava request it caused are one trace in the viewer.
- `TelegramHeartbeat`: while the bot polls, a `heartbeat` span every 15 minutes after asking
  Telegram who the bot is; the pipeline's watcher alerts when the beats stop.

Metadata only (N4): never the message text, the person's Telegram id or name, or an
exception's text. Hook-up, in src/bot/app.py: `configure_tracing(SERVICE_NAME)` once at
start-up, `instrument_dispatcher(dispatcher)` in `build_dispatcher`, and
`event_hooks={"request": [inject_trace_context]}` on the httpx client that reaches Ava.
"""

from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from typing import Any

import httpx
from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.types import TelegramObject, Update
from opentelemetry import propagate, trace
from opentelemetry.context import Context
from opentelemetry.trace import SpanKind, Status, StatusCode

from ava.telemetry import heartbeat

SERVICE_NAME = "ava-bot"
UPDATE_SPAN = "bot update"

tracer = trace.get_tracer(SERVICE_NAME)

Handler = Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]]


class UpdateTracing(BaseMiddleware):
    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        kind = event.event_type if isinstance(event, Update) else type(event).__name__
        # A root span: each update starts its own trace.
        with tracer.start_as_current_span(
            UPDATE_SPAN,
            context=Context(),
            kind=SpanKind.CONSUMER,
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            span.set_attribute("ava_bot.update.type", kind)
            try:
                result = await handler(event, data)
            except Exception as error:
                span.set_attribute("error.type", type(error).__name__)
                span.set_status(Status(StatusCode.ERROR))
                raise
            span.set_attribute("ava_bot.update.handled", result is not UNHANDLED)
            return result


async def inject_trace_context(request: httpx.Request) -> None:
    propagate.inject(request.headers)


class TelegramHeartbeat:
    """Started and stopped with polling, by the dispatcher's start-up and shut-down events."""

    def __init__(self) -> None:
        self._running = AsyncExitStack()

    async def start(self, bot: Bot) -> None:
        await self._running.enter_async_context(heartbeat(bot.get_me))

    async def stop(self) -> None:
        await self._running.aclose()


def instrument_dispatcher(dispatcher: Dispatcher) -> None:
    dispatcher.update.outer_middleware(UpdateTracing())
    beats = TelegramHeartbeat()
    dispatcher.startup.register(beats.start)
    dispatcher.shutdown.register(beats.stop)
