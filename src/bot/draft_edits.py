"""What the bot does when a draft is changed before ✅ (D20 addendum, D31).

Pick one of the amounts an unclear message could mean, type a corrected amount (✏️), or
choose a category. None of these saves anything: Yosan changes the draft
(`PATCH /v1/entries/drafts/{id}`) and the card comes back with ✅ to confirm. buttons.py
registers these handlers on its router.
"""

import uuid
from dataclasses import dataclass
from typing import Any

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.formatting import Text

from ava.parsing.amount import Currency
from ava.parsing.home_currency import parse_amount_in
from bot import layout, replies
from bot.approval import Tapped
from bot.button_data import EditAmount, EditRupiahAmount, PickAmount, PickCategory, ShowCategories
from bot.cell import sendable
from bot.lines import Lines
from bot.people import BotContext, approved_user


class Editing(StatesGroup):
    amount = State()  # waiting for a draft's corrected amount (✏️)


@dataclass(frozen=True)
class Saving:
    """Who saves which draft, and the lines to tell them in."""

    user_id: str
    draft_id: str
    lines: Lines


def saving_of(callback: CallbackQuery, tapped: Tapped, draft_id: uuid.UUID) -> Saving:
    return Saving(tapped.user_id, str(draft_id), replies.lines_for(callback.from_user))


@dataclass(frozen=True)
class Shown:
    """A message's text and buttons: a draft with its ✅ again, or why it's gone (no buttons)."""

    text: Text
    buttons: InlineKeyboardMarkup | None = None

    def sendable(self) -> dict[str, Any]:
        return {**sendable(self.text), "reply_markup": self.buttons}


async def _changed(
    context: BotContext, saving: Saving, amount: int | None = None, category: str | None = None
) -> Shown:
    """Changes the draft without saving it: every change comes back to be confirmed (✅)."""
    draft = await context.client.change_draft(saving.user_id, saving.draft_id, amount, category)
    if draft.get("status") not in ("draft", "choose_amount"):
        return Shown(layout.gone_card(draft, saving.lines))
    return Shown(layout.draft_card(draft, saving.lines), replies.draft_buttons(draft, saving.lines))


async def on_pick(
    callback: CallbackQuery,
    context: BotContext,
    callback_data: PickAmount,
    tapped: Tapped,
) -> None:
    saving = saving_of(callback, tapped, callback_data.draft_id)
    shown = await _changed(context, saving, amount=callback_data.amount)
    await tapped.shown.edit_text(**shown.sendable())
    await callback.answer()


async def on_categories(
    callback: CallbackQuery, callback_data: ShowCategories, tapped: Tapped
) -> None:
    """🏷️: swaps the draft's buttons for the categories to choose from."""
    lines = replies.lines_for(callback.from_user)
    buttons = replies.category_buttons(callback_data.draft_id, callback_data.direction, lines)
    await tapped.shown.edit_reply_markup(reply_markup=buttons)
    await callback.answer(lines.choose_category)


async def on_category(
    callback: CallbackQuery,
    context: BotContext,
    callback_data: PickCategory,
    tapped: Tapped,
) -> None:
    """A category tapped: the draft in it, shown again to be confirmed."""
    saving = saving_of(callback, tapped, callback_data.draft_id)
    shown = await _changed(context, saving, category=callback_data.category)
    await tapped.shown.edit_text(**shown.sendable())
    await callback.answer()


async def on_edit(
    callback: CallbackQuery,
    state: FSMContext,
    callback_data: EditAmount | EditRupiahAmount,
    tapped: Tapped,
) -> None:
    is_old_button = isinstance(callback_data, EditRupiahAmount)  # sent before yen: rupiah
    currency = Currency.IDR if is_old_button else callback_data.currency
    await state.set_state(Editing.amount)
    await state.update_data(draft_id=str(callback_data.draft_id), currency=currency.value)
    await tapped.shown.answer(replies.lines_for(callback.from_user).ask_amount)
    await callback.answer()


async def on_corrected_amount(message: Message, context: BotContext, state: FSMContext) -> None:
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
    shown = await _changed(context, saving, amount=amount)
    await message.answer(**shown.sendable())
