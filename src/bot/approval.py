"""The handlers only an approved person may reach (D23, D35), behind one check.

`approved_router()` makes a router whose handlers run only for someone Ava has approved
and who has accepted the agreement. The check is an inner middleware, so it runs after a
handler's own filters have picked it: a person not let in gets the one reply
`approved_user` sends ("waiting", or the agreement), and that handler is skipped without
aiogram trying another, such as the plain-text one, which would answer a second time. A
filter that returned False would let it fall through.

Message handlers under it take `user_id: str`; a button's handler takes `tapped: Tapped`,
who tapped and the message the button sits on. Handlers that must work for people not let in (/start
with an invite, /delete, /undo, the agreement and setup buttons) stay outside it.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from aiogram import BaseMiddleware, Router
from aiogram.types import CallbackQuery, Message, TelegramObject, User

from bot.people import BotContext, approved_user

# aiogram's middleware handler. aiogram types the context dict as dict[str, Any]; its values
# are what the dispatcher was given by name, so here they are objects a reader narrows.
type Handler = Callable[[TelegramObject, dict[str, object]], Awaitable[object]]


@dataclass(frozen=True)
class Tapped:
    """An approved person's tap: their user id in Ava, and the message the button is on."""

    user_id: str
    shown: Message


def _who_and_where(event: TelegramObject) -> tuple[User | None, Message | None]:
    """Who acted, and the message to reply to (for a button, the one it sits on)."""
    if isinstance(event, Message):
        return event.from_user, event
    if isinstance(event, CallbackQuery) and isinstance(event.message, Message):
        return event.from_user, event.message
    return None, None  # no sender, or a button on a message too old to edit


class ApprovedOnly(BaseMiddleware):
    async def __call__(
        self, handler: Handler, event: TelegramObject, data: dict[str, object]
    ) -> object:
        who, reply_to = _who_and_where(event)
        if who is None or reply_to is None:
            return None
        context = data["context"]
        if not isinstance(context, BotContext):  # bot/app.py sets it once at start-up
            raise TypeError("dispatcher['context'] is not a BotContext: set it in bot/app.py")
        user_id = await approved_user(who, reply_to, context)
        if user_id is None:
            return None  # approved_user has said why, if anything
        data["user_id"] = user_id
        if isinstance(event, CallbackQuery):
            data["tapped"] = Tapped(user_id, reply_to)
        return await handler(event, data)


def approved_router(name: str) -> Router:
    router = Router(name=name)
    router.message.middleware(ApprovedOnly())
    router.callback_query.middleware(ApprovedOnly())
    return router
