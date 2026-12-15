"""Ends a holding draft's wait for a typed answer (✏️ Keterangan, ➕ Jenis baru) when the
person taps another asset button instead.

Tapping ✅, a kind or 🗑 means they moved on. Without this, the wait outlived the draft:
the next everyday message ("kopi 35rb") became the description of a draft already saved
(answered "draft is gone", and no entry), or the name of a new asset kind. An inner
middleware on the assets router, so it runs only for that router's buttons; ✏️ and ➕
start their wait again after it.
"""

from collections.abc import Awaitable, Callable
from typing import Any, Final

from aiogram import BaseMiddleware
from aiogram.fsm.context import FSMContext
from aiogram.types import TelegramObject

from bot.holding_description import DescribingHolding
from bot.own_kinds import NamingKind

HOLDING_WAITS: Final = frozenset({DescribingHolding.text.state, NamingKind.name.state})

Handler = Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]]


class EndHoldingWaitOnTap(BaseMiddleware):
    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        state: FSMContext | None = data.get("state")
        if state is not None and await state.get_state() in HOLDING_WAITS:
            await state.clear()
        return await handler(event, data)
