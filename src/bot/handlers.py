"""What the bot does with each message and button (D20, D21, D23).

Every message first asks Ava who the person is: a newcomer is a pending user
and Arthur, and only Arthur, is told; a pending person gets nothing but a
"waiting" reply. An approved person's message is read into a draft entry;
if it isn't an entry, it is asked as a question and the answer streams into
one message. A photo with a caption drafts its entry and is attached when the
person saves it. Nothing is saved without a ✅.

The chat is the person's Ask thread, the same one the web shows (D37): every message
reaches Ava with the `telegram` channel, so Ava remembers the thread and keeps each
exchange, and `/new` starts her memory afresh.
"""

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart, StateFilter
from aiogram.types import LinkPreviewOptions, Message

from bot import replies
from bot.answers import CHANNEL, stream_answer
from bot.people import BotContext, approved_user, tell_admin_of_newcomer

INVITE_PREFIX = "join_"  # an invite link is t.me/<bot>?start=join_<token> (D23)
JOIN_REPLIES = {
    "requested": replies.JOIN_REQUESTED,
    "already_member": replies.ALREADY_MEMBER,
}


async def _join(message: Message, bot: Bot, context: BotContext, token: str) -> None:
    """Someone opened an invite link: they ask to join, and Arthur is told (D23)."""
    who = message.from_user
    assert who is not None  # checked by on_start
    person = await context.client.person(who.id, who.full_name, who.username)
    await tell_admin_of_newcomer(bot, who, person, context)
    joined = await context.client.join(person.user_id, token, who.full_name, who.username)
    if joined.get("is_new") and context.admin_telegram_id is not None:
        await bot.send_message(context.admin_telegram_id, replies.MEMBER_NOTICE)
    await message.answer(JOIN_REPLIES.get(str(joined.get("status")), replies.INVITE_INVALID))


async def on_start(message: Message, bot: Bot, context: BotContext, command: CommandObject) -> None:
    if message.from_user is None:
        return
    if command.args and command.args.startswith(INVITE_PREFIX):
        await _join(message, bot, context, command.args.removeprefix(INVITE_PREFIX))
        return
    if await approved_user(bot, message.from_user, message, context) is not None:
        await message.answer(replies.WELCOME)


async def _reply_to_draft(message: Message, draft: dict[str, object]) -> bool:
    """Shows a draft with its buttons, or says why there is none. True if a draft was shown."""
    status = draft.get("status")
    if status in ("draft", "choose_amount"):
        await message.answer(replies.draft_text(draft), reply_markup=replies.draft_buttons(draft))
        return True
    if status == "sensitive_number":
        await message.answer(replies.SENSITIVE)
    elif status == "unreadable":
        await message.answer(
            replies.FOREIGN_CURRENCY
            if draft.get("why") == "foreign_currency"
            else replies.UNREADABLE
        )
    elif draft.get("reason") == "awaiting_approval":
        await message.answer(replies.STILL_WAITING)
    return False


async def on_text(message: Message, bot: Bot, context: BotContext) -> None:
    if message.from_user is None or message.text is None or message.text.startswith("/"):
        return
    user_id = await approved_user(bot, message.from_user, message, context)
    if user_id is None:
        return
    draft = await context.client.draft(user_id, message.text, CHANNEL)
    if draft.get("status") == "not_an_entry":
        await stream_answer(message, context.client, user_id, message.text)
        return
    await _reply_to_draft(message, draft)


async def on_photo(message: Message, bot: Bot, context: BotContext) -> None:
    if message.from_user is None or not message.photo:
        return
    user_id = await approved_user(bot, message.from_user, message, context)
    if user_id is None:
        return
    if not message.caption:
        await message.answer(replies.PHOTO_NEEDS_CAPTION)
        return
    draft = await context.client.draft(user_id, message.caption, CHANNEL)
    if await _reply_to_draft(message, draft):
        context.photos[str(draft["draft_id"])] = message.photo[-1].file_id  # the largest size


async def on_delete(message: Message, bot: Bot, context: BotContext) -> None:
    if message.from_user is None:
        return
    if await approved_user(bot, message.from_user, message, context) is not None:
        await message.answer(replies.DELETE_ASK, reply_markup=replies.delete_buttons())


async def on_new_topic(message: Message, bot: Bot, context: BotContext) -> None:
    """`/new`: Ava answers from here without the earlier questions (D37)."""
    if message.from_user is None:
        return
    user_id = await approved_user(bot, message.from_user, message, context)
    if user_id is not None and await context.client.new_topic(user_id, CHANNEL):
        await message.answer(replies.NEW_TOPIC)


async def on_web(message: Message, bot: Bot, context: BotContext) -> None:
    """A one-time link that signs this person in on the web app (D30)."""
    if message.from_user is None:
        return
    user_id = await approved_user(bot, message.from_user, message, context)
    if user_id is None:
        return
    token = await context.client.signin_link(user_id)
    await message.answer(
        replies.signin_link(context.web_url, token),
        parse_mode=None,
        # Telegram would open the link to draw a preview; the page needs a tap anyway.
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def on_undo(message: Message, context: BotContext) -> None:
    if message.from_user is None:
        return
    who = message.from_user
    person = await context.client.person(who.id, who.full_name, who.username)
    is_undone = await context.client.undo_delete(person.user_id)
    await message.answer(replies.UNDONE if is_undone else replies.NOTHING_TO_UNDO)


def messages_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    router = Router()
    # Commands first: the first matching handler wins, and plain text would catch "/undo".
    router.message(CommandStart())(on_start)
    router.message(Command("delete"))(on_delete)
    router.message(Command("undo"))(on_undo)
    router.message(Command("web"))(on_web)
    router.message(Command("new"))(on_new_topic)
    router.message(F.text, StateFilter(None))(on_text)
    router.message(F.photo)(on_photo)
    return router
