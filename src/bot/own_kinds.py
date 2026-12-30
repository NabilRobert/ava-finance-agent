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
- Reading a message with the person's own kinds' names is in bot/holding_answers.py.
"""

from typing import Final

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from ava.content.asset_tables import MAX_KIND_NAME_CHARS
from ava.lists.category_names import tidy_name
from ava_client import AvaClient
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
from bot.asset_lines import ASSET_LINES, asset_lines_for
from bot.cell import sendable
from bot.frozen import Frozen, InChat, alert, on_telegram, read_frozen
from bot.holding_answers import SENSITIVE, unchanged_line
from bot.kind_lines import KIND_LINES, KindLines, kind_lines_for
from bot.known_kinds import KnownKinds
from bot.people import BotContext, keep_newest

MAX_KEPT_DRAFTS: Final = 200  # drafts whose own kinds are kept; the oldest go first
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


async def own_kinds_of(client: AvaClient, user_id: str, side: str) -> list[CustomKindResponse]:
    """The person's own kinds for one side, A to Z; none when Yosan refuses."""
    listed = await Holdings(client).kinds(user_id)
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
    listed = await own_kinds_of(context.client, tapped.user_id, callback_data.side)
    earlier = context.kind_choices.get(str(callback_data.draft_id), [])
    own = _in_kept_places(earlier, listed)
    kept = [str(each["kind_id"]) for each in own]
    keep_newest(context.kind_choices, str(callback_data.draft_id), kept, MAX_KEPT_DRAFTS)
    new_button = kind_lines_for(callback.from_user).new_button
    names = [str(each["name"]) for each in own]
    keyboard = kind_buttons(callback_data, names, asset_lines_for(callback.from_user), new_button)
    await tapped.shown.edit_reply_markup(reply_markup=keyboard)
    await callback.answer()


async def draft_in_kind(
    client: AvaClient, chat: InChat, user_id: str, draft_id: str, kind_id: str
) -> HoldingDraftResponse | str:
    """The draft with one of the person's own kinds, or the line saying why not: it doesn't
    fit (a draft in grams, a kind of the other side or deleted meanwhile), assets are off,
    the account is frozen (D102), or the draft is gone."""
    draft = await Holdings(client).change(user_id, draft_id, custom_kind_id=kind_id)
    if "draft_id" in draft:
        return {"status": "draft", **draft}
    if is_assets_off(draft) or read_frozen(draft) is not None:
        return unchanged_line(draft, chat)
    if draft.get("detail") in NOT_FITTING:
        return KIND_LINES[chat.language].not_fitting
    return ASSET_LINES[chat.language].gone  # an asset draft's line, never a kind's (bug 149)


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
    chat = on_telegram(callback.from_user)
    draft = await draft_in_kind(context.client, chat, tapped.user_id, draft_id, kind_id)
    if isinstance(draft, str):
        await alert(callback, tapped.shown, draft)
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


async def _existing(client: AvaClient, user_id: str, name: str, side: str) -> str | None:
    """The id of the person's kind with this name on this side, if they have one."""
    wanted = tidy_name(name).casefold()
    own = await own_kinds_of(client, user_id, side)
    found = [str(each["kind_id"]) for each in own if str(each["name"]).casefold() == wanted]
    return found[0] if found else None


async def made_or_existing_kind(
    client: AvaClient, kept_kinds: dict[str, KnownKinds], user_id: str, name: str, side: str
) -> tuple[str, str, str] | str | Frozen:
    """(kind id, its name, which line to say), or Yosan's reason for refusing it. WhatsApp's
    typed new kind uses it too (D119)."""
    answer = await Holdings(client).add_kind(user_id, name, side)
    if "kind" in answer:
        kept_kinds.pop(user_id, None)  # read the new name in messages at once
        return str(answer["kind"]["kind_id"]), str(answer["kind"]["name"]), "made"
    if is_assets_off(answer):
        return ASSETS_OFF
    frozen = read_frozen(answer)
    if frozen is not None:
        return frozen
    reason = str(answer.get("detail"))
    existing = await _existing(client, user_id, name, side) if reason == "name_taken" else None
    if existing is not None:
        return existing, tidy_name(name), "picked_existing"
    return reason


def kind_refusal_line(reason: str | Frozen, chat: InChat) -> str:
    """Why a new kind wasn't made."""
    if isinstance(reason, Frozen):
        return reason.line(chat)
    if reason == SENSITIVE:
        return replies.LINES[chat.language].sensitive
    if reason == ASSETS_OFF:
        return ASSET_LINES[chat.language].assets_off
    return getattr(KIND_LINES[chat.language], REFUSAL_LINES.get(reason, "bad_name"))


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
    chat = on_telegram(message.from_user)
    result = await made_or_existing_kind(
        context.client, context.own_kinds, user_id, name, str(waiting["side"])
    )
    if isinstance(result, str | Frozen):
        await message.answer(kind_refusal_line(result, chat))
        if result not in MENDED_BY_ANOTHER_NAME:
            await state.clear()
        return
    await state.clear()
    kind_id, kind_name, said = result
    await message.answer(getattr(kind_lines, said).format(name=kind_name))
    draft = await draft_in_kind(context.client, chat, user_id, str(waiting["draft_id"]), kind_id)
    if isinstance(draft, str):
        await message.answer(draft)
        return
    lines = asset_lines_for(message.from_user)
    await message.answer(
        reply_markup=card_buttons(draft, lines), **sendable(holding_card(draft, lines))
    )
