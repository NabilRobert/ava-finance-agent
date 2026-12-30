"""A holding draft's ✏️ Keterangan on Telegram (slice A6a): its description.

✏️ waits for the next message as the description, as "➕ Jenis baru" waits for a kind's
name (bot/own_kinds.py), until a button is tapped (bot/typed_waits.py).
Yosan keeps it with the draft and saves it on ✅. Text past the limit, or none, is asked
for again. A card or account number gets the answer a holding
name with one gets, and the bot keeps waiting, so the retyped text is the description
and not an entry. Ask never sends a description to the model.
"""

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from ava.request.fields import MAX_HOLDING_DESCRIPTION_CHARS
from ava_client.holding_types import HoldingDraftResponse
from ava_client.holdings import ASSETS_OFF, Holdings, is_assets_off
from bot import replies
from bot.approval import Tapped
from bot.asset_button_data import DescribeHolding
from bot.asset_cards import card_buttons, holding_card
from bot.asset_lines import asset_lines_for
from bot.cell import sendable
from bot.frozen import Frozen, on_telegram, read_frozen
from bot.people import BotContext

SENSITIVE = "sensitive_number"  # Yosan's 422 for a card or account number


class DescribingHolding(StatesGroup):
    text = State()  # waiting for a draft's description


async def on_describe(
    callback: CallbackQuery, state: FSMContext, callback_data: DescribeHolding, tapped: Tapped
) -> None:
    """✏️: the next message is the draft's description."""
    await state.set_state(DescribingHolding.text)
    await state.update_data(draft_id=str(callback_data.draft_id))
    await tapped.shown.answer(asset_lines_for(callback.from_user).ask_description)
    await callback.answer()


async def _described(
    context: BotContext, user_id: str, draft_id: str, text: str
) -> HoldingDraftResponse | str | Frozen:
    """The draft with its description, or why not: SENSITIVE, ASSETS_OFF, "gone" or Frozen."""
    draft = await Holdings(context.client).change(user_id, draft_id, description=text)
    if "draft_id" in draft:
        return draft
    if is_assets_off(draft):
        return ASSETS_OFF
    frozen = read_frozen(draft)
    if frozen is not None:
        return frozen
    return SENSITIVE if draft.get("detail") == SENSITIVE else "gone"


def _refusal_line(message: Message, reason: str | Frozen) -> str:
    """What the chat says when the description wasn't kept and the wait is over."""
    if reason == ASSETS_OFF:
        return asset_lines_for(message.from_user).assets_off
    if isinstance(reason, Frozen):
        return reason.line(on_telegram(message.from_user))
    return asset_lines_for(message.from_user).gone


async def on_description(
    message: Message, context: BotContext, state: FSMContext, user_id: str
) -> None:
    """The description: kept with the draft, and the card shown again with it."""
    lines = asset_lines_for(message.from_user)
    text = (message.text or "").strip()
    if not text or len(text) > MAX_HOLDING_DESCRIPTION_CHARS:
        await message.answer(lines.bad_description.format(limit=MAX_HOLDING_DESCRIPTION_CHARS))
        return  # still waiting
    waiting = await state.get_data()
    draft = await _described(context, user_id, str(waiting["draft_id"]), text)
    if draft == SENSITIVE:
        await message.answer(replies.lines_for(message.from_user).sensitive)
        return  # still waiting: "try again" means the description, not a new entry
    await state.clear()
    if isinstance(draft, str | Frozen):
        await message.answer(_refusal_line(message, draft))
        return
    await message.answer(
        reply_markup=card_buttons(draft, lines), **sendable(holding_card(draft, lines))
    )
