"""Assets on Telegram (D51, D55, D58): `/aset`, the switch, and holding drafts.

- `/aset` with assets off shows the notice and the switch; with them on, the total and its
  lines, worked out by Yosan.
- A message that reads as a holding (the same rules Yosan uses, src/ava/parsing/holdings.py)
  becomes a holding draft, for people with assets on: `offer_holding` is asked first by
  bot/handlers.py's on_text, and says False for everything else, which goes on as an entry
  or a question as before. "beli emas 2jt" asks: spending, or a holding?
- The card's buttons: ✅ saves, 🏷️ picks the kind (one of the person's own too, or a new
  one: bot/own_kinds.py, D61), ❌ drops it, and ✏️ sets its description
  (bot/holding_description.py); several holdings with the name ask which one.
"""

import uuid
from typing import TypeGuard

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.types import CallbackQuery, Message, User

from ava.parsing.holdings import ASK_KIND, read_holding
from ava_client.holding_types import HoldingDraftReadResponse
from ava_client.holdings import (
    ChangeAnswer,
    DraftAnswer,
    Holdings,
    is_assets_off,
)
from bot import replies
from bot.approval import Tapped, approved_router
from bot.asset_button_data import (
    DescribeHolding,
    DropHolding,
    NewKind,
    PickHolding,
    PickKind,
    PickOwnKind,
    SaveHolding,
    ShowKinds,
    SpendOrHold,
    SwitchAssets,
)
from bot.asset_cards import (
    card_buttons,
    holding_card,
    notice_message,
    spend_or_hold_buttons,
    switch_buttons,
    which_buttons,
    worth_message,
)
from bot.asset_lines import AssetLines, asset_lines_for
from bot.cell import sendable
from bot.frozen import is_frozen
from bot.holding_deletion import holding_deletion_router, switch_off_buttons
from bot.holding_deletion_lines import deletion_lines_for
from bot.holding_description import DescribingHolding, on_describe, on_description
from bot.language import language_of
from bot.own_kinds import (
    NamingKind,
    kinds_for_reading,
    on_kind_name,
    on_new_kind,
    on_pick_own_kind,
    on_show_kinds,
)
from bot.people import BotContext, keep_newest

MAX_WAITING = 200  # messages kept for "spending or holding?"; the oldest go first


async def on_aset(message: Message, context: BotContext, user_id: str) -> None:
    """Silent, like an unknown command, until assets open (BOT_ASSETS_OPEN)."""
    if not context.assets_open:
        return
    holdings = Holdings(context.client)
    lines = asset_lines_for(message.from_user)
    if not await holdings.is_on(user_id):
        notice = await holdings.notice(language_of(message.from_user))
        buttons = switch_buttons(int(notice["version"]), lines)
        await message.answer(reply_markup=buttons, **sendable(notice_message(str(notice["text"]))))
        return
    worth = worth_message(await holdings.worth(user_id), lines)
    off = switch_off_buttons(deletion_lines_for(message.from_user))
    await message.answer(reply_markup=off, **sendable(worth))


async def on_switch(
    callback: CallbackQuery, context: BotContext, callback_data: SwitchAssets, tapped: Tapped
) -> None:
    lines = asset_lines_for(callback.from_user)
    if callback_data.is_on:
        await Holdings(context.client).switch(tapped.user_id, True, callback_data.notice_version)
    await tapped.shown.edit_text(lines.switched_on if callback_data.is_on else lines.not_now_reply)
    await callback.answer()


def _is_draft(answer: DraftAnswer) -> TypeGuard[HoldingDraftReadResponse]:
    return answer.get("status") == "draft"


async def _show_draft(
    message: Message, context: BotContext, draft: HoldingDraftReadResponse, lines: AssetLines
) -> None:
    choices = draft.get("which_holding") or []
    draft_id = uuid.UUID(str(draft["draft_id"]))
    if choices:
        context.holding_choices[str(draft_id)] = [choice["holding_id"] for choice in choices]
        names = [choice["name"] for choice in choices]
        await message.answer(lines.which_holding, reply_markup=which_buttons(draft_id, names))
        return
    await message.answer(
        reply_markup=card_buttons(draft, lines), **sendable(holding_card(draft, lines))
    )


async def _reply(message: Message, context: BotContext, draft: DraftAnswer) -> bool:
    """Shows the draft, or says why there is none; False when it's no holding after all."""
    lines = asset_lines_for(message.from_user)
    status, reason = draft.get("status"), draft.get("reason")
    if _is_draft(draft):
        await _show_draft(message, context, draft, lines)
    elif status == "sensitive_number":
        await message.answer(replies.lines_for(message.from_user).sensitive)
    elif reason == "too_many_holdings":
        await message.answer(lines.too_many)
    elif is_frozen(draft):  # paused at their request (D102)
        await message.answer(replies.lines_for(message.from_user).frozen)
    elif reason == "rate_limited":
        await message.answer(replies.lines_for(message.from_user).slow_down)
    else:
        return False  # not a holding, or assets off: an entry or a question, as before
    return True


def _keep_waiting(context: BotContext, text: str) -> str:
    token = uuid.uuid4().hex[:12]
    keep_newest(context.waiting_texts, token, text, MAX_WAITING)
    return token


async def offer_holding(message: Message, context: BotContext, user_id: str, text: str) -> bool:
    """True when the message became a holding draft (or the spending-or-holding question).
    A message with no holding word may still name one of the person's own kinds (D61)."""
    read = read_holding(text)
    if read is None:
        read = read_holding(text, own_kinds=await kinds_for_reading(context, user_id))
    if read is None or not await Holdings(context.client).is_on(user_id):
        return False
    if read == ASK_KIND:
        lines = asset_lines_for(message.from_user)
        buttons = spend_or_hold_buttons(_keep_waiting(context, text), lines)
        await message.answer(lines.spend_or_hold, reply_markup=buttons)
        return True
    return await _reply(message, context, await Holdings(context.client).draft(user_id, text))


async def on_spend_or_hold(
    callback: CallbackQuery, context: BotContext, callback_data: SpendOrHold, tapped: Tapped
) -> None:
    from bot.handlers import entry_from_text  # here, not at the top: handlers imports this module

    text = context.waiting_texts.pop(callback_data.token, None)
    await callback.answer()
    if text is None:
        await tapped.shown.edit_text(asset_lines_for(callback.from_user).gone)
        return
    await tapped.shown.delete()
    # The question is the bot's own message, so its sender is the bot: the replies read the
    # language from the sender, and must find the person who tapped.
    asked = tapped.shown.model_copy(update={"from_user": callback.from_user})
    if callback_data.is_holding:  # "aset" first: always a holding (D55)
        draft = await Holdings(context.client).draft(tapped.user_id, f"aset {text}")
        if is_assets_off(draft):  # switched off since the question was asked
            await asked.answer(asset_lines_for(callback.from_user).assets_off)
            return
        await _reply(asked, context, draft)
    else:
        await entry_from_text(asked, context, tapped.user_id, text)


def _unchanged_line(draft: ChangeAnswer, who: User | None) -> str:
    """Why a change left no card: assets off, the account frozen (D102), or "gone"."""
    if is_assets_off(draft):
        return asset_lines_for(who).assets_off
    if is_frozen(draft):
        return replies.lines_for(who).frozen
    return asset_lines_for(who).gone


async def _edit_card(tapped: Tapped, draft: ChangeAnswer, who: User | None) -> None:
    """The changed card, or why not: a change answers {"detail": ...} for a draft already
    saved or dropped from another card, and an old card keeps its buttons."""
    if "draft_id" not in draft:
        await tapped.shown.edit_text(_unchanged_line(draft, who))
        return
    lines = asset_lines_for(who)
    await tapped.shown.edit_text(
        reply_markup=card_buttons(draft, lines), **sendable(holding_card(draft, lines))
    )


async def on_save(
    callback: CallbackQuery, context: BotContext, callback_data: SaveHolding, tapped: Tapped
) -> None:
    lines = asset_lines_for(callback.from_user)
    saved = await Holdings(context.client).confirm(tapped.user_id, str(callback_data.draft_id))
    if saved.get("status") == "gone":
        # Saved or dropped already, most often by a double tap: the card already says which,
        # so "gone" goes in a toast instead of overwriting "Saved."
        await callback.answer(lines.gone)
        return
    if saved.get("status") == "saved":
        await tapped.shown.edit_text(f"{lines.saved}\n{tapped.shown.text or ''}")
    elif saved.get("reason") == "too_many_holdings":
        await tapped.shown.edit_text(lines.too_many)
    elif saved.get("reason") == "unit_not_for_holding":
        await tapped.shown.edit_text(lines.other_unit)
    elif is_assets_off(saved):
        await tapped.shown.edit_text(lines.assets_off)
    elif is_frozen(saved):  # paused since the card was shown (D102)
        await tapped.shown.edit_text(replies.lines_for(callback.from_user).frozen)
    else:
        await tapped.shown.edit_text(lines.gone)
    await callback.answer()


async def on_pick_kind(
    callback: CallbackQuery, context: BotContext, callback_data: PickKind, tapped: Tapped
) -> None:
    draft_id = str(callback_data.draft_id)
    draft = await Holdings(context.client).change(tapped.user_id, draft_id, kind=callback_data.kind)
    await _edit_card(tapped, draft, callback.from_user)
    await callback.answer()


async def on_pick_holding(
    callback: CallbackQuery, context: BotContext, callback_data: PickHolding, tapped: Tapped
) -> None:
    draft_id = str(callback_data.draft_id)
    choices = context.holding_choices.pop(draft_id, None)
    if choices is None:
        # Picked already, most often by a double tap: the card shown by the first tap stays,
        # since its draft is alive and its ✅ still saves it.
        await callback.answer()
        return
    lines = asset_lines_for(callback.from_user)
    if not 0 <= callback_data.index < len(choices):  # a forged -1 would pick from the end
        await tapped.shown.edit_text(lines.gone)
    else:
        holding_id = choices[callback_data.index]
        draft = await Holdings(context.client).change(
            tapped.user_id, draft_id, holding_id=holding_id
        )
        await _edit_card(tapped, draft, callback.from_user)
    await callback.answer()


async def on_drop(
    callback: CallbackQuery, context: BotContext, callback_data: DropHolding, tapped: Tapped
) -> None:
    lines = asset_lines_for(callback.from_user)
    dropped = await Holdings(context.client).discard(tapped.user_id, str(callback_data.draft_id))
    await tapped.shown.edit_text(
        lines.dropped if dropped.get("status") == "discarded" else lines.gone
    )
    await callback.answer()


def assets_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    router = Router()
    approved = approved_router("approved assets")
    approved.message(Command("aset"))(on_aset)
    approved.callback_query(SwitchAssets.filter())(on_switch)
    approved.callback_query(SpendOrHold.filter())(on_spend_or_hold)
    approved.callback_query(SaveHolding.filter())(on_save)
    approved.callback_query(ShowKinds.filter())(on_show_kinds)
    approved.callback_query(PickKind.filter())(on_pick_kind)
    approved.callback_query(PickOwnKind.filter())(on_pick_own_kind)
    approved.callback_query(NewKind.filter())(on_new_kind)
    approved.message(StateFilter(NamingKind.name), F.text, ~F.text.startswith("/"))(on_kind_name)
    approved.callback_query(DescribeHolding.filter())(on_describe)
    approved.message(StateFilter(DescribingHolding.text), F.text, ~F.text.startswith("/"))(
        on_description
    )
    approved.callback_query(PickHolding.filter())(on_pick_holding)
    approved.callback_query(DropHolding.filter())(on_drop)
    router.include_router(approved)
    router.include_router(holding_deletion_router())
    return router
