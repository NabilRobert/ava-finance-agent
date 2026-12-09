"""What the bot does when a button is tapped (D20, A8, D35).

Save, pick, correct or drop a draft; delete; accept or decline the agreement.

Saving a draft that came with a photo attaches the photo to the new entry:
the bot fetches it from Telegram only then, and Ava encrypts and stores it.
"""

import uuid
from dataclasses import dataclass
from typing import Any

import httpx
from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.formatting import Text

from ava.parsing.amount import Currency
from ava.parsing.home_currency import parse_amount_in
from ava_client import Accepting, Upload
from bot import agreement, answers, layout, replies, setup
from bot.approval import Tapped, approved_router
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
    RateAnswer,
    SaveDraft,
    SetupStep,
    ShowCategories,
)
from bot.cell import sendable
from bot.lines import Lines
from bot.people import BotContext, approved_user, ask_to_join, known_user, tell_admin_of_newcomer


class Editing(StatesGroup):
    amount = State()  # waiting for a draft's corrected amount (✏️)


@dataclass(frozen=True)
class Saving:
    """Who saves which draft, and the lines to tell them in."""

    user_id: str
    draft_id: str
    lines: Lines


def _saving(callback: CallbackQuery, tapped: Tapped, draft_id: uuid.UUID) -> Saving:
    return Saving(tapped.user_id, str(draft_id), replies.lines_for(callback.from_user))


async def _save(bot: Bot, context: BotContext, saving: Saving) -> Text:
    """Confirms the draft and attaches its waiting photo; returns what to tell the person."""
    user_id, draft_id = saving.user_id, saving.draft_id
    entry: dict[str, Any] = await context.client.confirm(user_id, draft_id)
    if entry.get("status") != "saved":
        return layout.gone_card(entry, saving.lines)
    file_id = context.photos.pop(draft_id, None)
    if file_id is not None:
        downloaded = await bot.download(file_id)
        if downloaded is not None:
            await context.client.attach(user_id, entry, Upload(downloaded.read()))
    return layout.saved_card(entry, file_id is not None, saving.lines)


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


async def on_save(
    callback: CallbackQuery,
    bot: Bot,
    context: BotContext,
    callback_data: SaveDraft,
    tapped: Tapped,
) -> None:
    saving = _saving(callback, tapped, callback_data.draft_id)
    text = await _save(bot, context, saving)
    await tapped.shown.edit_text(**sendable(text))
    await callback.answer()


async def on_pick(
    callback: CallbackQuery,
    context: BotContext,
    callback_data: PickAmount,
    tapped: Tapped,
) -> None:
    saving = _saving(callback, tapped, callback_data.draft_id)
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
    saving = _saving(callback, tapped, callback_data.draft_id)
    shown = await _changed(context, saving, category=callback_data.category)
    await tapped.shown.edit_text(**shown.sendable())
    await callback.answer()


async def on_drop(
    callback: CallbackQuery,
    context: BotContext,
    callback_data: DropDraft,
    tapped: Tapped,
) -> None:
    draft_id = str(callback_data.draft_id)
    context.photos.pop(draft_id, None)
    dropped = await context.client.discard(tapped.user_id, draft_id)
    is_dropped = dropped.get("status") == "discarded"
    lines = replies.lines_for(callback.from_user)
    not_saved = layout.not_saved_card(tapped.shown.text, lines)
    await tapped.shown.edit_text(
        **sendable(not_saved if is_dropped else layout.gone_card(dropped, lines))
    )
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
        prompt = agreement.AgreementPrompt(invite_token or None)
        await agreement.show_agreement(message, who, context.client, context.web_url, prompt)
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
    router.message(StateFilter(Editing.amount), F.text)(on_corrected_amount)
    router.callback_query(DeleteAnswer.filter())(on_delete_answer)
    router.callback_query(AcceptTerms.filter())(on_accept)
    router.callback_query(AcceptTermsToJoin.filter())(on_accept)
    router.callback_query(DeclineTerms.filter())(on_decline)
    router.callback_query(SetupStep.filter())(setup.on_setup)
    # A draft's buttons only for approved people (bot/approval.py).
    approved = approved_router("approved buttons")
    approved.callback_query(SaveDraft.filter())(on_save)
    approved.callback_query(PickAmount.filter())(on_pick)
    approved.callback_query(DropDraft.filter())(on_drop)
    approved.callback_query(ShowCategories.filter())(on_categories)
    approved.callback_query(PickCategory.filter())(on_category)
    approved.callback_query(EditAmount.filter())(on_edit)
    approved.callback_query(EditRupiahAmount.filter())(on_edit)
    approved.callback_query(RateAnswer.filter())(answers.on_rate)
    router.include_router(approved)
    return router
