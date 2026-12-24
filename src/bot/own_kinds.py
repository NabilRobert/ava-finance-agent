"""A holding draft's 🏷️ kinds on Telegram, the person's own among them (D61), and their
names read in messages.

- 🏷️ lists the fixed kinds, then the person's own for the draft's side (as Yosan orders
  them, A to Z), then "➕ Jenis baru". One of their own carries its place in a list kept
  for that draft, as its id and name are longer than a button holds. A kind keeps its
  place when the list is shown again (one made since goes last), so an older list's
  buttons still pick what they showed.
- "➕ Jenis baru" waits for the next message as the name, until a button is tapped
  (bot/typed_waits.py). Yosan makes the kind for the
  draft's side (it capitalises the name and picks the look) and the draft takes it. A name
  the person already has, on that side, gives the draft that one instead; one they have
  for the other side is said to be taken. A name Yosan refuses that another name would
  mend (a card number, a name taken) keeps the wait going.
- `kinds_for_reading` gives the holding reader the person's own kinds' names, kept for a
  few minutes (bot/known_kinds.py says why).
"""

import time
from typing import Final

import httpx
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, User

from ava.content.asset_tables import MAX_KIND_NAME_CHARS
from ava.lists.category_names import tidy_name
from ava.metadata.vocabulary import HoldingSide
from ava.parsing.holdings import OwnKinds
from ava_client.holding_types import CustomKindResponse, HoldingDraftResponse
from ava_client.holdings import (
    ASSETS_OFF,
    Holdings,
    is_assets_off,
)
from bot import replies
from bot.approval import Tapped
from bot.asset_button_data import NewKind, PickOwnKind, ShowKinds
from bot.asset_cards import card_buttons, holding_card, kind_buttons
from bot.asset_lines import asset_lines_for
from bot.cell import sendable
from bot.frozen import FROZEN, is_frozen
from bot.kind_lines import KindLines, kind_lines_for
from bot.known_kinds import MAX_KEPT_PEOPLE, KnownKinds
from bot.people import BotContext, keep_newest

MAX_KEPT_DRAFTS: Final = 200  # drafts whose own kinds are kept; the oldest go first
SENSITIVE: Final = "sensitive_number"  # Yosan's 422 for a card or account number
# Yosan's refusals of a new kind's name, and what the bot then says; any other is bad_name.
# name_taken reaches here only for the other side: one on the draft's side is picked.
REFUSAL_LINES: Final = {
    "too_many": "too_many",
    "name_is_fixed": "is_fixed",
    "name_taken": "taken_other_side",
}
# Refusals another name mends: the bot keeps waiting for it, as ✏️ does after a card
# number (bot/holding_description.py), so the retry isn't read as an entry.
MENDED_BY_ANOTHER_NAME: Final = ("bad_name", SENSITIVE, "name_taken")
# Yosan's refusals of a kind for a draft (src/ava/holdings/kind_choice.py).
NOT_FITTING: Final = ("unit_not_for_kind", "kind_not_for_side", "unknown_kind")


class NamingKind(StatesGroup):
    name = State()  # waiting for a new kind's name


async def kinds_for_reading(context: BotContext, user_id: str) -> OwnKinds:
    """The person's own kinds' names and sides; none with assets off.

    Assets are checked first, so someone with them off makes no kinds call (Yosan would
    refuse it). Only Yosan's list itself is kept, never a refusal or an error: a kept empty
    answer hid their kinds for minutes after assets were switched on again (bug 122). Yosan
    unreachable reads as none, not kept, so the message still goes on as an entry."""
    now = time.monotonic()
    known = context.own_kinds.get(user_id)
    if known is not None and known.is_fresh(now):
        return known.kinds
    holdings = Holdings(context.client)
    try:
        if not await holdings.is_on(user_id):
            return ()
        listed = await holdings.kinds(user_id)
    except httpx.HTTPError:  # a timeout, or Yosan down: the entry needs no kinds
        return ()
    if "custom" not in listed:  # a refusal or an error: nothing to keep
        return ()
    custom: list[CustomKindResponse] = listed["custom"]
    kinds = tuple((str(each["name"]), HoldingSide(each["side"])) for each in custom)
    keep_newest(context.own_kinds, user_id, KnownKinds(now, kinds), MAX_KEPT_PEOPLE)
    return kinds


async def _own_of_side(context: BotContext, user_id: str, side: str) -> list[CustomKindResponse]:
    listed = await Holdings(context.client).kinds(user_id)
    custom: list[CustomKindResponse] = listed.get("custom", [])
    return [each for each in custom if each["side"] == side]


def _in_kept_places(earlier: list[str], own: list[CustomKindResponse]) -> list[CustomKindResponse]:
    """The kinds in the places this draft's earlier list gave them, new ones last: an older
    🏷️ list's buttons carry those places, so they still pick what they showed. A kind
    deleted since frees no place safely, so then the list starts again, A to Z."""
    by_id = {str(each["kind_id"]): each for each in own}
    if not all(kind_id in by_id for kind_id in earlier):
        return own
    added = [each for each in own if str(each["kind_id"]) not in earlier]
    return [by_id[kind_id] for kind_id in earlier] + added


async def on_show_kinds(
    callback: CallbackQuery, context: BotContext, callback_data: ShowKinds, tapped: Tapped
) -> None:
    """🏷️: swaps the card's buttons for the kinds to pick from."""
    listed = await _own_of_side(context, tapped.user_id, callback_data.side)
    earlier = context.kind_choices.get(str(callback_data.draft_id), [])
    own = _in_kept_places(earlier, listed)
    kept = [str(each["kind_id"]) for each in own]
    keep_newest(context.kind_choices, str(callback_data.draft_id), kept, MAX_KEPT_DRAFTS)
    new_button = kind_lines_for(callback.from_user).new_button
    names = [str(each["name"]) for each in own]
    keyboard = kind_buttons(callback_data, names, asset_lines_for(callback.from_user), new_button)
    await tapped.shown.edit_reply_markup(reply_markup=keyboard)
    await callback.answer()


async def _pick(
    context: BotContext, who: User | None, user_id: str, draft_id: str, kind_id: str
) -> HoldingDraftResponse | str:
    """The draft with the kind, or the line saying why not: it doesn't fit (a draft in
    grams, a kind of the other side or deleted meanwhile), assets are off, the account is
    frozen (D102), or the draft is gone."""
    draft = await Holdings(context.client).change(user_id, draft_id, custom_kind_id=kind_id)
    if "draft_id" in draft:
        return {"status": "draft", **draft}
    if is_assets_off(draft):
        return asset_lines_for(who).assets_off
    if is_frozen(draft):
        return replies.lines_for(who).frozen
    kind_lines = kind_lines_for(who)
    return kind_lines.not_fitting if draft.get("detail") in NOT_FITTING else kind_lines.gone


async def on_pick_own_kind(
    callback: CallbackQuery, context: BotContext, callback_data: PickOwnKind, tapped: Tapped
) -> None:
    """One of the person's own tapped: the card shows the draft in it."""
    draft_id = str(callback_data.draft_id)
    kept = context.kind_choices.get(draft_id, [])
    kind_lines = kind_lines_for(callback.from_user)
    # Kept before a restart, or never; a negative place is forged, and would count from the end.
    if not 0 <= callback_data.index < len(kept):
        await callback.answer(kind_lines.gone, show_alert=True)
        return
    kind_id = kept[callback_data.index]
    draft = await _pick(context, callback.from_user, tapped.user_id, draft_id, kind_id)
    if isinstance(draft, str):
        await callback.answer(draft, show_alert=True)
        return
    lines = asset_lines_for(callback.from_user)
    await tapped.shown.edit_text(
        reply_markup=card_buttons(draft, lines), **sendable(holding_card(draft, lines))
    )
    await callback.answer()


async def on_new_kind(
    callback: CallbackQuery, state: FSMContext, callback_data: NewKind, tapped: Tapped
) -> None:
    """➕: the next message is the new kind's name."""
    await state.set_state(NamingKind.name)
    await state.update_data(draft_id=str(callback_data.draft_id), side=callback_data.side)
    await tapped.shown.answer(kind_lines_for(callback.from_user).ask_name)
    await callback.answer()


async def _existing(context: BotContext, user_id: str, name: str, side: str) -> str | None:
    """The id of the person's kind with this name on this side, if they have one."""
    wanted = tidy_name(name).casefold()
    own = await _own_of_side(context, user_id, side)
    found = [str(each["kind_id"]) for each in own if str(each["name"]).casefold() == wanted]
    return found[0] if found else None


async def _made_or_existing(
    context: BotContext, user_id: str, name: str, side: str
) -> tuple[str, str, str] | str:
    """(kind id, its name, which line to say), or Yosan's reason for refusing it."""
    answer = await Holdings(context.client).add_kind(user_id, name, side)
    if "kind" in answer:
        context.own_kinds.pop(user_id, None)  # read the new name in messages at once
        return str(answer["kind"]["kind_id"]), str(answer["kind"]["name"]), "made"
    if is_assets_off(answer):
        return ASSETS_OFF
    if is_frozen(answer):
        return FROZEN
    reason = str(answer.get("detail"))
    existing = await _existing(context, user_id, name, side) if reason == "name_taken" else None
    if existing is not None:
        return existing, tidy_name(name), "picked_existing"
    return reason


def _refusal_line(who: User | None, reason: str) -> str:
    if reason == SENSITIVE:
        return replies.lines_for(who).sensitive
    if reason == ASSETS_OFF:
        return asset_lines_for(who).assets_off
    if reason == FROZEN:
        return replies.lines_for(who).frozen
    return getattr(kind_lines_for(who), REFUSAL_LINES.get(reason, "bad_name"))


async def on_kind_name(
    message: Message, context: BotContext, state: FSMContext, user_id: str
) -> None:
    """The new kind's name: made, or the existing one, and the draft takes it."""
    kind_lines: KindLines = kind_lines_for(message.from_user)
    name = (message.text or "").strip()
    if not name or len(name) > MAX_KIND_NAME_CHARS:
        await message.answer(kind_lines.bad_name)  # still waiting for a name
        return
    waiting = await state.get_data()
    result = await _made_or_existing(context, user_id, name, str(waiting["side"]))
    if isinstance(result, str):
        await message.answer(_refusal_line(message.from_user, result))
        if result not in MENDED_BY_ANOTHER_NAME:
            await state.clear()
        return
    await state.clear()
    kind_id, kind_name, said = result
    await message.answer(getattr(kind_lines, said).format(name=kind_name))
    draft = await _pick(context, message.from_user, user_id, str(waiting["draft_id"]), kind_id)
    if isinstance(draft, str):
        await message.answer(draft)
        return
    lines = asset_lines_for(message.from_user)
    await message.answer(
        reply_markup=card_buttons(draft, lines), **sendable(holding_card(draft, lines))
    )
