"""What the bot does when a button is tapped: save, pick, correct or drop a draft; delete (D20, A8).

Saving a draft that came with a photo attaches the photo to the new entry:
the bot fetches it from Telegram only then, and Ava encrypts and stores it.
"""

from dataclasses import dataclass
from typing import Any

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from ava.parsing.amount import parse_amount
from ava_client import Upload
from bot import replies
from bot.people import BotContext, approved_user


@dataclass(frozen=True)
class Change:
    """What the person changed on the draft before saving it."""

    amount: int | None = None
    category: str | None = None


class Editing(StatesGroup):
    amount = State()  # waiting for a draft's corrected amount (✏️)


async def _user_of(callback: CallbackQuery, bot: Bot, context: BotContext) -> str | None:
    if not isinstance(callback.message, Message):
        return None  # the message is too old to edit
    return await approved_user(bot, callback.from_user, callback.message, context)


async def _save(
    bot: Bot,
    context: BotContext,
    user_id: str,
    draft_id: str,
    change: Change | None = None,
) -> str:
    """Confirms the draft and attaches its waiting photo; returns what to tell the person."""
    change = change or Change()
    entry: dict[str, Any] = await context.client.confirm(
        user_id, draft_id, change.amount, change.category
    )
    if entry.get("status") != "saved":
        return replies.gone_text(entry)
    file_id = context.photos.pop(draft_id, None)
    if file_id is not None:
        downloaded = await bot.download(file_id)
        if downloaded is not None:
            await context.client.attach(user_id, entry, Upload(downloaded.read()))
    return replies.saved_text(entry, has_photo=file_id is not None)


async def on_save(callback: CallbackQuery, bot: Bot, context: BotContext) -> None:
    user_id = await _user_of(callback, bot, context)
    if user_id is None or callback.data is None or not isinstance(callback.message, Message):
        return
    text = await _save(bot, context, user_id, callback.data.removeprefix("save:"))
    await callback.message.edit_text(text)
    await callback.answer()


async def on_pick(callback: CallbackQuery, bot: Bot, context: BotContext) -> None:
    user_id = await _user_of(callback, bot, context)
    if user_id is None or callback.data is None or not isinstance(callback.message, Message):
        return
    _, draft_id, amount = callback.data.split(":")
    text = await _save(bot, context, user_id, draft_id, Change(amount=int(amount)))
    await callback.message.edit_text(text)
    await callback.answer()


async def on_categories(callback: CallbackQuery, bot: Bot, context: BotContext) -> None:
    """🏷️: swaps the draft's buttons for the categories to choose from."""
    user_id = await _user_of(callback, bot, context)
    if user_id is None or callback.data is None or not isinstance(callback.message, Message):
        return
    _, draft_id, direction = callback.data.split(":")
    await callback.message.edit_reply_markup(
        reply_markup=replies.category_buttons(draft_id, direction)
    )
    await callback.answer(replies.CHOOSE_CATEGORY)


async def on_category(callback: CallbackQuery, bot: Bot, context: BotContext) -> None:
    """A category tapped: saves the draft in it."""
    user_id = await _user_of(callback, bot, context)
    if user_id is None or callback.data is None or not isinstance(callback.message, Message):
        return
    _, draft_id, category = callback.data.split(":", 2)
    text = await _save(bot, context, user_id, draft_id, Change(category=category))
    await callback.message.edit_text(text)
    await callback.answer()


async def on_drop(callback: CallbackQuery, bot: Bot, context: BotContext) -> None:
    user_id = await _user_of(callback, bot, context)
    if user_id is None or callback.data is None or not isinstance(callback.message, Message):
        return
    draft_id = callback.data.removeprefix("drop:")
    context.photos.pop(draft_id, None)
    dropped = await context.client.discard(user_id, draft_id)
    is_dropped = dropped.get("status") == "discarded"
    await callback.message.edit_text(
        replies.DISCARDED if is_dropped else replies.gone_text(dropped)
    )
    await callback.answer()


async def on_edit(
    callback: CallbackQuery, bot: Bot, context: BotContext, state: FSMContext
) -> None:
    user_id = await _user_of(callback, bot, context)
    if user_id is None or callback.data is None or not isinstance(callback.message, Message):
        return
    await state.set_state(Editing.amount)
    await state.update_data(draft_id=callback.data.removeprefix("edit:"))
    await callback.message.answer(replies.ASK_AMOUNT)
    await callback.answer()


async def on_corrected_amount(
    message: Message, bot: Bot, context: BotContext, state: FSMContext
) -> None:
    if message.from_user is None or message.text is None:
        return
    amount = parse_amount(message.text)
    if not isinstance(amount, int):
        await message.answer(replies.AMOUNT_NOT_READ)  # ambiguous or no amount: ask again
        return
    user_id = await approved_user(bot, message.from_user, message, context)
    if user_id is None:
        return
    draft_id = str((await state.get_data())["draft_id"])
    await state.clear()
    await message.answer(await _save(bot, context, user_id, draft_id, Change(amount=amount)))


async def on_delete_answer(callback: CallbackQuery, bot: Bot, context: BotContext) -> None:
    user_id = await _user_of(callback, bot, context)
    if user_id is None or not isinstance(callback.message, Message):
        return
    if callback.data != "delete:yes":
        await callback.message.edit_text(replies.DELETE_NOT_DONE)
    else:
        pending = await context.client.delete_me(user_id)
        await callback.message.edit_text(replies.deletion_pending(str(pending["delete_after"])))
    await callback.answer()


def buttons_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    router = Router()
    router.callback_query(F.data.startswith("save:"))(on_save)
    router.callback_query(F.data.startswith("pick:"))(on_pick)
    router.callback_query(F.data.startswith("drop:"))(on_drop)
    router.callback_query(F.data.startswith("cats:"))(on_categories)
    router.callback_query(F.data.startswith("cat:"))(on_category)
    router.callback_query(F.data.startswith("edit:"))(on_edit)
    router.message(StateFilter(Editing.amount), F.text)(on_corrected_amount)
    router.callback_query(F.data.startswith("delete:"))(on_delete_answer)
    return router
