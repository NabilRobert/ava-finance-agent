"""Who is writing (D21, D23): Ava's user id for a Telegram account, and the bot's shared state."""

from dataclasses import dataclass, field

from aiogram import Bot
from aiogram.types import Message, User

from ava_client import AvaClient, Person
from bot import replies


@dataclass
class BotContext:
    client: AvaClient
    admin_telegram_id: int | None
    # Photos waiting for their draft's ✅, by draft id: Telegram's file id, not the photo.
    photos: dict[str, str] = field(default_factory=dict[str, str])
    # Where /web's sign-in link points (D30).
    web_url: str = "http://127.0.0.1:8080"


async def tell_admin_of_newcomer(bot: Bot, who: User, person: Person, context: BotContext) -> None:
    """The first time someone writes, the admin, and only the admin, hears who it is."""
    if not person.is_new or context.admin_telegram_id is None:
        return
    notice = replies.newcomer_notice(who.full_name, who.username, who.id, person.user_id)
    await bot.send_message(context.admin_telegram_id, notice, parse_mode=None)


async def approved_user(bot: Bot, who: User, reply_to: Message, context: BotContext) -> str | None:
    """Ava's user id if approved; otherwise replies, tells Arthur of a newcomer, and returns None.

    Asked on every message, so an approval takes effect at once.
    """
    person = await context.client.person(who.id, who.full_name, who.username)
    await tell_admin_of_newcomer(bot, who, person, context)
    if person.status == "pending":
        await reply_to.answer(replies.WAITING if person.is_new else replies.STILL_WAITING)
        return None
    if person.status != "approved":
        return None  # declined: the bot stays silent
    return person.user_id
