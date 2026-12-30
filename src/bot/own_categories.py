"""A draft's 🏷️ categories on Telegram, the person's own among them (D60).

- 🏷️ lists the built-ins, the person's own, then the catch-all (Lainnya, Pemasukan Lain)
  last, as Yosan orders them; then "➕ Kategori baru". A built-in's button carries its
  name; one of the person's own carries its place in a list kept for that draft, as its
  name can be longer than a button holds.
- "➕ Kategori baru" waits for the next message as the name. Yosan makes the category (it
  capitalises the name and picks the look) and the draft is filed under it. A name the
  person already has, or a built-in's, files the draft there instead, unless that category
  is of the other side: names are unique across spending and income, and Yosan refuses an
  income filed under a spending category.
"""

from typing import Final, Literal

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from ava.lists.category_names import tidy_name
from ava.parsing.keywords import INCOME_CATEGORIES, SPENDING_CATEGORIES
from ava_client import AvaClient
from ava_client.categories import Categories
from bot import replies
from bot.approval import Tapped
from bot.button_data import DropDraft, NewCategory, PickCategory, PickOwnCategory, ShowCategories
from bot.category_lines import CategoryLines, category_lines_for
from bot.draft_edits import changed_draft, saving_by, saving_of
from bot.frozen import Frozen, on_telegram, read_frozen
from bot.lines import Lines
from bot.people import BotContext, keep_newest

CATEGORIES_PER_ROW: Final = 3
MAX_KEPT_DRAFTS: Final = 200  # drafts whose own categories are kept; the oldest go first
MAX_NAME_CHARS: Final = 40  # Yosan's limit on a category's name
FILED_THERE: Final = ("name_taken", "name_is_fixed")  # the name exists: file the draft there
SENSITIVE: Final = "sensitive_number"
OTHER_SIDE: Final = "other_side"  # the bot's own reason: the name exists, for the other side

CategoryRefusal = Literal[
    "bad_name",  # Ava: not a name it takes
    "sensitive_number",  # Ava: it looks like a card or account number
    "too_many",  # Ava: the person has the most categories there can be
    "other_side",  # the bot's own: the name exists, for the other side
    "not_known",  # any other answer from Ava: told as a bad name, and not waited on
]
"""Why a new category wasn't made."""
FiledSaying = Literal["made", "filed_existing"]
"""What the bot says about where the draft went: a CategoryLines field of that name."""

# Ava's refusals the bot knows by name; any other is "not_known".
AVA_REFUSALS: Final[tuple[CategoryRefusal, ...]] = ("bad_name", SENSITIVE, "too_many")
# Refusals another name can mend: the bot keeps waiting for it, as ✏️ Keterangan does.
MENDED_BY_ANOTHER_NAME: Final[tuple[CategoryRefusal, ...]] = ("bad_name", SENSITIVE, OTHER_SIDE)


class NamingCategory(StatesGroup):
    name = State()  # waiting for a new category's name


def _button(
    text: str, data: PickCategory | PickOwnCategory | NewCategory | DropDraft
) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data.pack())


def category_keyboard(
    data: ShowCategories, own: list[str], lines: Lines, category_lines: CategoryLines
) -> InlineKeyboardMarkup:
    """The built-ins, the person's own, the catch-all last; then ➕ and drop."""
    draft_id = data.draft_id
    *named, catch_all = INCOME_CATEGORIES if data.direction == "income" else SPENDING_CATEGORIES
    built_in = [_button(name, PickCategory(draft_id=draft_id, category=name)) for name in named]
    theirs = [
        _button(name, PickOwnCategory(draft_id=draft_id, index=index))
        for index, name in enumerate(own)
    ]
    last = _button(catch_all, PickCategory(draft_id=draft_id, category=catch_all))
    buttons = [*built_in, *theirs, last]
    rows = [
        buttons[at : at + CATEGORIES_PER_ROW] for at in range(0, len(buttons), CATEGORIES_PER_ROW)
    ]
    new = _button(
        category_lines.new_button, NewCategory(draft_id=data.draft_id, direction=data.direction)
    )
    drop = _button(lines.discard_button, DropDraft(draft_id=data.draft_id))
    return InlineKeyboardMarkup(inline_keyboard=[*rows, [new], [drop]])


async def on_categories(
    callback: CallbackQuery, context: BotContext, callback_data: ShowCategories, tapped: Tapped
) -> None:
    """🏷️: swaps the draft's buttons for the categories to choose from."""
    lines = replies.lines_for(callback.from_user)
    own = await Categories(context.client).own_names(tapped.user_id, callback_data.direction)
    keep_newest(context.category_choices, str(callback_data.draft_id), own, MAX_KEPT_DRAFTS)
    keyboard = category_keyboard(callback_data, own, lines, category_lines_for(callback.from_user))
    await tapped.shown.edit_reply_markup(reply_markup=keyboard)
    await callback.answer(lines.choose_category)


async def on_own_category(
    callback: CallbackQuery, context: BotContext, callback_data: PickOwnCategory, tapped: Tapped
) -> None:
    """One of the person's own tapped: the draft in it, shown again to be confirmed."""
    own = context.category_choices.get(str(callback_data.draft_id), [])
    # Kept before a restart, or never; a negative place is forged, and would count from the end.
    if not 0 <= callback_data.index < len(own):
        await callback.answer(category_lines_for(callback.from_user).gone, show_alert=True)
        return
    saving = saving_of(callback, tapped, callback_data.draft_id)
    shown = await changed_draft(context, saving, {"category": own[callback_data.index]})
    await tapped.shown.edit_text(**shown.sendable())
    await callback.answer()


async def on_new_category(
    callback: CallbackQuery, state: FSMContext, callback_data: NewCategory, tapped: Tapped
) -> None:
    """➕: the next message is the new category's name."""
    await state.set_state(NamingCategory.name)
    await state.update_data(draft_id=str(callback_data.draft_id), direction=callback_data.direction)
    await tapped.shown.answer(category_lines_for(callback.from_user).ask_name)
    await callback.answer()


async def made_or_existing(
    client: AvaClient, user_id: str, name: str, direction: str
) -> tuple[str, FiledSaying] | CategoryRefusal | Frozen:
    """(name to file under, what to say), or the reason it can't be done. WhatsApp's
    typed new category uses it too (D109)."""
    answer = await Categories(client).add(user_id, name, direction)
    if "category" in answer:
        return answer["category"]["name"], "made"
    frozen = read_frozen(answer)  # a refusal carries `reason`, not `detail`
    if frozen is not None:
        return frozen
    detail = str(answer.get("detail"))
    if detail not in FILED_THERE:
        return _refusal_of(detail)
    existing = await _existing_on_side(client, user_id, name, direction)
    return (existing, "filed_existing") if existing else OTHER_SIDE


def _refusal_of(detail: str) -> CategoryRefusal:
    """Ava's refusal word as a CategoryRefusal; one the bot doesn't know is "not_known"."""
    for reason in AVA_REFUSALS:
        if detail == reason:
            return reason
    return "not_known"


def filed_line(category_lines: CategoryLines, said: FiledSaying, name: str) -> str:
    """Where the draft went, in these lines: a category made, or one the person had."""
    lines = {"made": category_lines.made, "filed_existing": category_lines.filed_existing}
    return lines[said].format(name=name)


async def _existing_on_side(
    client: AvaClient, user_id: str, name: str, direction: str
) -> str | None:
    """The category of this name on the draft's side, built-in or the person's own; None
    when the name is the other side's."""
    built_in = INCOME_CATEGORIES if direction == "income" else SPENDING_CATEGORIES
    own = await Categories(client).own_names(user_id, direction)
    wanted = tidy_name(name).casefold()
    for existing in [*built_in, *own]:
        if existing.casefold() == wanted:
            return existing
    return None


def _refusal_line(message: Message, reason: CategoryRefusal | Frozen) -> str:
    if isinstance(reason, Frozen):
        return reason.line(on_telegram(message.from_user))
    if reason == SENSITIVE:
        return replies.lines_for(message.from_user).sensitive
    category_lines = category_lines_for(message.from_user)
    refusals = {"too_many": category_lines.too_many, OTHER_SIDE: category_lines.other_side}
    return refusals.get(reason, category_lines.bad_name)


async def on_category_name(
    message: Message, context: BotContext, state: FSMContext, user_id: str
) -> None:
    """The new category's name: made, or the existing one, and the draft filed under it."""
    category_lines = category_lines_for(message.from_user)
    name = (message.text or "").strip()
    if not name or len(name) > MAX_NAME_CHARS:
        await message.answer(category_lines.bad_name)  # still waiting for a name
        return
    waiting = await state.get_data()
    result = await made_or_existing(context.client, user_id, name, str(waiting["direction"]))
    if isinstance(result, str | Frozen):
        await message.answer(_refusal_line(message, result))
        if result not in MENDED_BY_ANOTHER_NAME:
            await state.clear()
        return
    await state.clear()
    filed_under, said = result
    await message.answer(filed_line(category_lines, said, filed_under))
    saving = saving_by(message.from_user, user_id, str(waiting["draft_id"]))
    shown = await changed_draft(context, saving, {"category": filed_under})
    await message.answer(**shown.sendable())
