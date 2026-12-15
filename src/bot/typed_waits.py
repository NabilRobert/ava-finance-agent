"""Ends the bot's wait for a typed answer when the person taps any button first. The
waits: a holding's ✏️ Keterangan and ➕ Jenis baru, a spending's ✏️ amount, new name and ➕
category, and the typed word that deletes holdings.

A tap means they moved on. Without this, a wait outlived its draft: the next everyday
message ("kopi 35rb") became the description, amount or name of a draft already saved
(answered "draft is gone", and no entry), or a new asset kind or category. An outer
middleware on the dispatcher's buttons, so it sees every router's; a button that starts a
wait starts it again after it. A command doesn't end a wait: it runs, and the bot keeps
waiting ("/help" while naming, then the name; D20 addendum).
"""

from collections.abc import Awaitable, Callable
from typing import Any, Final

from aiogram import BaseMiddleware, Dispatcher
from aiogram.fsm.context import FSMContext
from aiogram.types import TelegramObject

from bot.draft_edits import Editing
from bot.holding_deletion import Deleting
from bot.holding_description import DescribingHolding
from bot.own_categories import NamingCategory
from bot.own_kinds import NamingKind

TYPED_WAITS: Final = frozenset(
    {
        DescribingHolding.text.state,
        NamingKind.name.state,
        Editing.amount.state,
        Editing.name.state,
        NamingCategory.name.state,
        Deleting.word.state,
    }
)

Handler = Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]]


class EndTypedWait(BaseMiddleware):
    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        state: FSMContext | None = data.get("state")
        if state is not None and await state.get_state() in TYPED_WAITS:
            await state.clear()
        return await handler(event, data)


def end_waits_on_a_tap(dispatcher: Dispatcher) -> None:
    dispatcher.callback_query.outer_middleware(EndTypedWait())
