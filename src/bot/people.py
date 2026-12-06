"""Who is writing (D21, D23, D35): Ava's user id for a Telegram account, and the bot's shared state.

Anyone who hasn't accepted the newest agreement sees it before anything else, and
a newcomer is registered only when they accept, so Ava keeps nothing of theirs
before that. The admin, and only the admin, hears of a newcomer then.
"""

from dataclasses import dataclass, field

from aiogram import Bot
from aiogram.types import Message, User

from ava_client import AvaClient, Person
from bot import replies
from bot.agreement import show_agreement
from bot.language import language_of
from bot.newcomer_limit import NewcomerLimit


@dataclass
class BotContext:
    client: AvaClient
    admin_telegram_id: int | None
    # Photos waiting for their draft's ✅, by draft id: Telegram's file id, not the photo.
    photos: dict[str, str] = field(default_factory=dict[str, str])
    # Where /web's sign-in link and the agreement's full text point (D30, D35).
    web_url: str = "http://127.0.0.1:8080"
    newcomers: NewcomerLimit = field(default_factory=NewcomerLimit)


async def tell_admin_of_newcomer(bot: Bot, who: User, person: Person, context: BotContext) -> None:
    """The first time someone accepts, the admin, and only the admin, hears who it is."""
    if not person.is_new or person.user_id is None or context.admin_telegram_id is None:
        return
    notice = replies.newcomer_notice(who.full_name, who.username, who.id, person.user_id)
    await bot.send_message(context.admin_telegram_id, notice, parse_mode=None)


async def approved_user(who: User, reply_to: Message, context: BotContext) -> str | None:
    """Ava's user id if approved and the agreement accepted; otherwise replies and returns None.

    Asked on every message, so an approval or a new agreement takes effect at once.
    """
    person = await context.client.person(
        who.id, who.full_name, who.username, language=language_of(who)
    )
    if person.status == "declined":
        return None  # declined by the admin: the bot stays silent
    is_newcomer = person.needs_agreement or person.status == "pending"
    if is_newcomer and not context.newcomers.may_reply(who.id):
        return None  # past the newcomer limit: silent, so the shared reply cap stays free
    if person.needs_agreement:
        await show_agreement(reply_to, who, context.client, context.web_url)
        return None
    if person.status == "pending":
        await reply_to.answer(replies.lines_for(who).still_waiting)
        return None
    return person.user_id


async def known_user(who: User, context: BotContext) -> str | None:
    """An approved person's user id even before they accept a new agreement.

    Deleting one's data is the way to withdraw consent (D35), so it must work
    for someone who declined the agreement.
    """
    person = await context.client.person(
        who.id, who.full_name, who.username, language=language_of(who)
    )
    return person.user_id if person.status == "approved" else None


async def ask_to_join(bot: Bot, context: BotContext, who: User, person: Person, token: str) -> str:
    """Someone with an invite link asks to join its business; returns the reply (D23).

    The admin is told when the request is new.
    """
    lines = replies.lines_for(who)
    if person.user_id is None:
        return lines.invite_invalid
    joined = await context.client.join(person.user_id, token, who.full_name, who.username)
    if joined.get("is_new") and context.admin_telegram_id is not None:
        await bot.send_message(context.admin_telegram_id, replies.MEMBER_NOTICE)
    join_replies = {"requested": lines.join_requested, "already_member": lines.already_member}
    return join_replies.get(str(joined.get("status")), lines.invite_invalid)
