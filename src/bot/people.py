"""Who is writing (D21, D23): Ava's user id for a Telegram account, and the bot's shared state."""

from dataclasses import dataclass, field

from aiogram import Bot
from aiogram.types import Message, User

from bot import replies
from bot.ava_client import AvaClient


@dataclass
class BotContext:
    client: AvaClient
    admin_telegram_id: int | None
    # Photos waiting for their draft's ✅, by draft id: Telegram's file id, not the photo.
    photos: dict[str, str] = field(default_factory=dict[str, str])


async def approved_user(bot: Bot, who: User, reply_to: Message, context: BotContext) -> str | None:
    """Ava's user id if approved; otherwise replies, tells Arthur of a newcomer, and returns None.

    Asked on every message, so an approval takes effect at once.
    """
    person = await context.client.person(who.id, who.full_name, who.username)
    if person.is_new and context.admin_telegram_id is not None:
        await bot.send_message(context.admin_telegram_id, replies.NEWCOMER_NOTICE)
    if person.status == "pending":
        await reply_to.answer(replies.WAITING if person.is_new else replies.STILL_WAITING)
        return None
    if person.status != "approved":
        return None  # declined: the bot stays silent
    return person.user_id
