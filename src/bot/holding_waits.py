"""Ends a holding draft's wait for a typed answer (✏️ Keterangan, ➕ Jenis baru) when the
person does something else first: taps any button, or sends a command.

Either means they moved on. Without this, the wait outlived the draft: the next everyday
message ("kopi 35rb") became the description of a draft already saved (answered "draft is
gone", and no entry), or the name of a new asset kind. An outer middleware on the
dispatcher, so it sees every router's buttons and commands; ✏️ and ➕ start their wait
again after it.
"""

from collections.abc import Awaitable, Callable
from typing import Any, Final

from aiogram import BaseMiddleware, Dispatcher
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, TelegramObject

from bot.holding_description import DescribingHolding
from bot.own_kinds import NamingKind

HOLDING_WAITS: Final = frozenset({DescribingHolding.text.state, NamingKind.name.state})

Handler = Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]]


def _moves_on(event: TelegramObject) -> bool:
    """A button tap, or a command; any other message may be the awaited answer."""
    if isinstance(event, Message):
        return (event.text or "").startswith("/")
    return True


class EndHoldingWait(BaseMiddleware):
    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        state: FSMContext | None = data.get("state")
        if _moves_on(event) and state is not None and await state.get_state() in HOLDING_WAITS:
            await state.clear()
        return await handler(event, data)


def end_holding_waits_on_moving_on(dispatcher: Dispatcher) -> None:
    dispatcher.callback_query.outer_middleware(EndHoldingWait())
    dispatcher.message.outer_middleware(EndHoldingWait())
