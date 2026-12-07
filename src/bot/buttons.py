"""What the bot does when a button is tapped (D20, A8, D35).

Save, pick, correct or drop a draft; delete; accept or decline the agreement.

Saving a draft that came with a photo attaches the photo to the new entry:
the bot fetches it from Telegram only then, and Ava encrypts and stores it.
"""

from dataclasses import dataclass
from typing import Any

import httpx
from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.formatting import Text

from ava.parsing.amount import Currency
from ava.parsing.home_currency import parse_amount_in
from ava_client import Accepting, Upload
from bot import agreement, layout, replies, setup
from bot.button_data import (
    AcceptTerms,
    AcceptTermsToJoin,
    DeclineTerms,
    DeleteAnswer,
    DropDraft,
    EditAmount,
    EditRupiahAmount,
    PickAmount,
    PickCategory,
    SaveDraft,
    SetupStep,
    ShowCategories,
)
from bot.cell import sendable
from bot.lines import Lines
from bot.people import BotContext, approved_user, ask_to_join, known_user, tell_admin_of_newcomer


@dataclass(frozen=True)
class Change:
    """What the person changed on the draft before saving it."""

    amount: int | None = None
    category: str | None = None


class Editing(StatesGroup):
    amount = State()  # waiting for a draft's corrected amount (✏️)


async def _user_of(callback: CallbackQuery, context: BotContext) -> str | None:
    if not isinstance(callback.message, Message):
        return None  # the message is too old to edit
    return await approved_user(callback.from_user, callback.message, context)


@dataclass(frozen=True)
class Saving:
    """Who saves which draft, and the lines to tell them in."""

    user_id: str
    draft_id: str
    lines: Lines


async def _save(
    bot: Bot, context: BotContext, saving: Saving, change: Change | None = None
) -> Text:
    """Confirms the draft and attaches its waiting photo; returns what to tell the person."""
    change = change or Change()
    user_id, draft_id = saving.user_id, saving.draft_id
    entry: dict[str, Any] = await context.client.confirm(
        user_id, draft_id, change.amount, change.category
    )
    if entry.get("status") != "saved":
        return layout.gone_card(entry, saving.lines)
    file_id = context.photos.pop(draft_id, None)
    if file_id is not None:
        downloaded = await bot.download(file_id)
        if downloaded is not None:
            await context.client.attach(user_id, entry, Upload(downloaded.read()))
    return layout.saved_card(entry, file_id is not None, saving.lines)


async def on_save(
    callback: CallbackQuery, bot: Bot, context: BotContext, callback_data: SaveDraft
) -> None:
    user_id = await _user_of(callback, context)
    if user_id is None or not isinstance(callback.message, Message):
        return
    saving = Saving(user_id, str(callback_data.draft_id), replies.lines_for(callback.from_user))
    text = await _save(bot, context, saving)
    await callback.message.edit_text(**sendable(text))
    await callback.answer()


async def on_pick(
    callback: CallbackQuery, bot: Bot, context: BotContext, callback_data: PickAmount
) -> None:
    user_id = await _user_of(callback, context)
    if user_id is None or not isinstance(callback.message, Message):
        return
    saving = Saving(user_id, str(callback_data.draft_id), replies.lines_for(callback.from_user))
    text = await _save(bot, context, saving, Change(amount=callback_data.amount))
    await callback.message.edit_text(**sendable(text))
    await callback.answer()


async def on_categories(
    callback: CallbackQuery, context: BotContext, callback_data: ShowCategories
) -> None:
    """🏷️: swaps the draft's buttons for the categories to choose from."""
    user_id = await _user_of(callback, context)
    if user_id is None or not isinstance(callback.message, Message):
        return
    lines = replies.lines_for(callback.from_user)
    buttons = replies.category_buttons(callback_data.draft_id, callback_data.direction, lines)
    await callback.message.edit_reply_markup(reply_markup=buttons)
    await callback.answer(lines.choose_category)


async def on_category(
    callback: CallbackQuery, bot: Bot, context: BotContext, callback_data: PickCategory
) -> None:
    """A category tapped: saves the draft in it."""
    user_id = await _user_of(callback, context)
    if user_id is None or not isinstance(callback.message, Message):
        return
    saving = Saving(user_id, str(callback_data.draft_id), replies.lines_for(callback.from_user))
    text = await _save(bot, context, saving, Change(category=callback_data.category))
    await callback.message.edit_text(**sendable(text))
    await callback.answer()


async def on_drop(callback: CallbackQuery, context: BotContext, callback_data: DropDraft) -> None:
    user_id = await _user_of(callback, context)
    if user_id is None or not isinstance(callback.message, Message):
        return
    draft_id = str(callback_data.draft_id)
    context.photos.pop(draft_id, None)
    dropped = await context.client.discard(user_id, draft_id)
    is_dropped = dropped.get("status") == "discarded"
    lines = replies.lines_for(callback.from_user)
    shown = layout.not_saved_card(callback.message.text, lines)
    await callback.message.edit_text(
        **sendable(shown if is_dropped else layout.gone_card(dropped, lines))
    )
    await callback.answer()


async def on_edit(
    callback: CallbackQuery,
    context: BotContext,
    state: FSMContext,
    callback_data: EditAmount | EditRupiahAmount,
) -> None:
    user_id = await _user_of(callback, context)
    if user_id is None or not isinstance(callback.message, Message):
        return
    is_old_button = isinstance(callback_data, EditRupiahAmount)  # sent before yen: rupiah
    currency = Currency.IDR if is_old_button else callback_data.currency
    await state.set_state(Editing.amount)
    await state.update_data(draft_id=str(callback_data.draft_id), currency=currency.value)
    await callback.message.answer(replies.lines_for(callback.from_user).ask_amount)
    await callback.answer()


async def on_corrected_amount(
    message: Message, bot: Bot, context: BotContext, state: FSMContext
) -> None:
    if message.from_user is None or message.text is None:
        return
    editing = await state.get_data()
    currency = Currency.JPY if editing.get("currency") == Currency.JPY else Currency.IDR
    amount = parse_amount_in(message.text, currency)
    if not isinstance(amount, int):
        # Ambiguous or no amount: ask again.
        await message.answer(replies.lines_for(message.from_user).amount_not_read)
        return
    user_id = await approved_user(message.from_user, message, context)
    if user_id is None:
        return
    draft_id = str(editing["draft_id"])
    await state.clear()
    saving = Saving(user_id, draft_id, replies.lines_for(message.from_user))
    saved = await _save(bot, context, saving, Change(amount=amount))
    await message.answer(**sendable(saved))


async def on_delete_answer(
    callback: CallbackQuery, context: BotContext, callback_data: DeleteAnswer
) -> None:
    # known_user, not approved_user: someone who declined the agreement may still delete (D35).
    user_id = await known_user(callback.from_user, context)
    if user_id is None or not isinstance(callback.message, Message):
        return
    lines = replies.lines_for(callback.from_user)
    if callback_data.answer != "yes":
        await callback.message.edit_text(lines.delete_not_done)
    else:
        pending = await context.client.delete_me(user_id)
        delete_after = str(pending["delete_after"])
        await callback.message.edit_text(**sendable(layout.deletion_pending(delete_after, lines)))
    await callback.answer()


CONFLICT = 409  # Ava's answer when the agreement changed after it was shown


async def on_accept(
    callback: CallbackQuery,
    bot: Bot,
    context: BotContext,
    callback_data: AcceptTerms | AcceptTermsToJoin,
) -> None:
    """Accept: registers a newcomer with their acceptance (D35), then tells the admin."""
    if not isinstance(callback.message, Message):
        return
    who, message, version = callback.from_user, callback.message, callback_data.version
    invite_token = getattr(callback_data, "invite_token", "")
    try:
        person = await context.client.person(
            who.id, who.full_name, who.username, accepting=Accepting(version)
        )
    except httpx.HTTPStatusError as error:
        if error.response.status_code != CONFLICT:
            raise
        await message.edit_reply_markup(reply_markup=None)
        await agreement.show_agreement(message, who, context.client, context.web_url, invite_token)
        await callback.answer()
        return
    language = agreement.language_of(who)
    accepted = agreement.ACCEPTED[language].format(version=version)
    shown = agreement.with_bold_heading(f"{message.text}\n\n{accepted}")
    await message.edit_text(**sendable(shown))
    await callback.answer()
    await tell_admin_of_newcomer(bot, who, person, context)
    if invite_token:
        await message.answer(await ask_to_join(bot, context, who, person, invite_token))
    elif person.status == "pending":
        await message.answer(replies.lines_for(who).waiting)
    elif person.status == "approved":
        await message.answer(**sendable(layout.welcome(replies.lines_for(who))))


async def on_decline(callback: CallbackQuery, context: BotContext) -> None:
    """Decline: a newcomer leaves no trace; someone already in Ava keeps their data."""
    if not isinstance(callback.message, Message):
        return
    who = callback.from_user
    person = await context.client.person(who.id, who.full_name, who.username)  # stores nothing
    replies_by_language = (
        agreement.DECLINED_NEWCOMER if person.user_id is None else agreement.DECLINED_USER
    )
    await callback.message.edit_text(replies_by_language[agreement.language_of(who)])
    await callback.answer()


def buttons_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    router = Router()
    router.callback_query(SaveDraft.filter())(on_save)
    router.callback_query(PickAmount.filter())(on_pick)
    router.callback_query(DropDraft.filter())(on_drop)
    router.callback_query(ShowCategories.filter())(on_categories)
    router.callback_query(PickCategory.filter())(on_category)
    router.callback_query(EditAmount.filter())(on_edit)
    router.callback_query(EditRupiahAmount.filter())(on_edit)
    router.message(StateFilter(Editing.amount), F.text)(on_corrected_amount)
    router.callback_query(DeleteAnswer.filter())(on_delete_answer)
    router.callback_query(AcceptTerms.filter())(on_accept)
    router.callback_query(AcceptTermsToJoin.filter())(on_accept)
    router.callback_query(DeclineTerms.filter())(on_decline)
    router.callback_query(SetupStep.filter())(setup.on_setup)
    return router
