"""Assets on Telegram (D51, D55, D58): `/aset`, the switch, and holding drafts.

- `/aset` shows the notice and its switch, or the total (bot/assets_switch.py).
- A message that reads as a holding (the same rules Yosan uses, src/ava/parsing/holdings.py)
  becomes a holding draft, for people with assets on: `offer_holding` is asked first by
  bot/handlers.py's on_text, and says False for everything else, which goes on as an entry
  or a question as before. "beli emas 2jt" asks: spending, or a holding? So does "tabungan
  bca 15jt" with assets off; "holding" then shows the notice, and goes on once they're on.
- The card's buttons: ✅ saves, 🏷️ picks the kind (one of the person's own too, or a new
  one: bot/own_kinds.py, D61), ❌ drops it, and ✏️ sets its description
  (bot/holding_description.py); several holdings with the name ask which one.
"""

import uuid
from typing import TypeGuard

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.types import CallbackQuery, Message, User

from ava.parsing.holdings import ASK_KIND
from ava_client.holding_types import HoldingDraftReadResponse
from ava_client.holdings import (
    ChangeAnswer,
    DraftAnswer,
    Holdings,
    is_assets_off,
)
from bot.answers import send_kind_line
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
    SwitchForHolding,
)
from bot.asset_cards import (
    card_buttons,
    holding_card,
    spend_or_hold_buttons,
    which_buttons,
)
from bot.asset_lines import AssetLines, asset_lines_for
from bot.assets_switch import keep_waiting, on_aset, on_switch, show_notice, switch_on
from bot.cell import sendable
from bot.commands import TelegramCommand
from bot.frozen import on_telegram
from bot.holding_answers import (
    left_out_text,
    not_drafted_line,
    read_as_holding,
    refusal_before_asking,
    saved_text,
    unchanged_line,
    unsaved_line,
)
from bot.holding_deletion import holding_deletion_router
from bot.holding_description import DescribingHolding, on_describe, on_description
from bot.language import language_of
from bot.own_kinds import (
    NamingKind,
    on_kind_name,
    on_new_kind,
    on_pick_own_kind,
    on_show_kinds,
)
from bot.people import BotContext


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
    if _is_draft(draft):
        lines = asset_lines_for(message.from_user)
        await _show_draft(message, context, draft, lines)
        others = left_out_text(draft["left_out"], lines)
        if others is not None:
            await message.answer(others, parse_mode=None)
        if message.photo:
            await message.answer(lines.photo_not_kept)
        return True
    why = not_drafted_line(draft, on_telegram(message.from_user))
    if why is None:
        return False  # not a holding, or assets off: an entry or a question, as before
    await message.answer(why)
    return True


async def offer_holding(message: Message, context: BotContext, user_id: str, text: str) -> bool:
    """True when the message became a holding draft (or the spending-or-holding question). A
    photo of what could be spending ("beli emas 2jt", or savings while assets are off) is a
    receipt, so it stays an entry without asking."""
    read = await read_as_holding(
        context.client, context.own_kinds, user_id, text, context.assets_open
    )
    if read is None or (read == ASK_KIND and message.photo):
        return False
    await send_kind_line(message, text)  # a holding beside the kind line: the line first (D156)
    if read == ASK_KIND:
        lines = asset_lines_for(message.from_user)
        refused = await refusal_before_asking(
            Holdings(context.client), user_id, text, on_telegram(message.from_user)
        )
        if refused is not None:
            await message.answer(refused)
            return True
        buttons = spend_or_hold_buttons(keep_waiting(context, text), lines)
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
        await _hold(asked, context, tapped.user_id, text)
    else:
        await entry_from_text(asked, context, tapped.user_id, text)


async def _hold(asked: Message, context: BotContext, user_id: str, text: str) -> None:
    """The text as a holding; with assets off, the notice first, and the text waits for it."""
    draft = await Holdings(context.client).draft(user_id, f"aset {text}")
    if not is_assets_off(draft):
        await _reply(asked, context, draft)
    elif context.assets_open:
        await show_notice(asked, context, keep_waiting(context, text))
    else:
        await asked.answer(asset_lines_for(asked.from_user).assets_off)


async def on_switch_for(
    callback: CallbackQuery, context: BotContext, callback_data: SwitchForHolding, tapped: Tapped
) -> None:
    """The notice shown for a holding (D119): switched on, its card follows; not now says
    nothing was saved."""
    await callback.answer()
    token = callback_data.token
    if not callback_data.is_on:
        context.waiting_texts.pop(token, None)
        lines = asset_lines_for(callback.from_user)
        await tapped.shown.edit_text(lines.nothing_saved.format(spending=lines.spending_button))
        return
    if not await switch_on(callback, context, callback_data.notice_version, tapped, token):
        return
    text = context.waiting_texts.pop(token, None)
    if text is None:
        return  # a second tap, or a restart since: assets are on, and nothing waits
    asked = tapped.shown.model_copy(update={"from_user": callback.from_user})
    await _hold(asked, context, tapped.user_id, text)


async def _edit_card(tapped: Tapped, draft: ChangeAnswer, who: User | None) -> None:
    """The changed card, or why not: a change answers {"detail": ...} for a draft already
    saved or dropped from another card, and an old card keeps its buttons."""
    if "draft_id" not in draft:
        await tapped.shown.edit_text(unchanged_line(draft, on_telegram(who)))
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
    language = language_of(callback.from_user)
    if saved.get("status") == "saved":
        await tapped.shown.edit_text(saved_text(tapped.shown.text or "", language))
    else:
        await tapped.shown.edit_text(unsaved_line(saved, on_telegram(callback.from_user)))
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
    approved.message(Command(TelegramCommand.ASSETS))(on_aset)
    approved.callback_query(SwitchAssets.filter())(on_switch)
    approved.callback_query(SwitchForHolding.filter())(on_switch_for)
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
