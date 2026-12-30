"""What the bot does when a button is tapped (D20, A8, D35).

Save or drop a draft; delete; accept or decline the agreement. Changing a draft before
✅ (pick an amount, correct it, choose a category) is in draft_edits.py.

Saving a draft that came with a photo attaches the photo to the new entry:
the bot fetches it from Telegram only then, and Ava encrypts and stores it.
"""

import httpx
from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.types import CallbackQuery, Message
from aiogram.utils.formatting import Text

from ava_client import Accepting, JsonObject, Upload
from bot import agreement, answers, layout, own_categories, replies, setup
from bot.approval import Tapped, approved_router
from bot.button_data import (
    AcceptTerms,
    AcceptTermsToJoin,
    DeclineTerms,
    DeleteAnswer,
    DropDraft,
    EditAmount,
    EditRupiahAmount,
    NewCategory,
    PickAmount,
    PickCategory,
    PickOwnCategory,
    QuickAsk,
    RateAnswer,
    RenameDraft,
    SaveDraft,
    SetupStep,
    ShowCategories,
)
from bot.cell import sendable
from bot.decisions import ask_to_join, tell_admin_of_newcomer
from bot.draft_edits import (
    Editing,
    Saving,
    on_category,
    on_corrected_amount,
    on_edit,
    on_new_name,
    on_pick,
    on_rename,
    saving_of,
)
from bot.frozen import on_telegram
from bot.limit_lines import photo_refused_line, refusal_of
from bot.people import DECLINED, BotContext, known_user
from bot.save_tips import offered_tips, telegram_tip_line
from bot.whatsapp_connect import ConnectWhatsApp, on_connect_whatsapp


async def _save(bot: Bot, context: BotContext, saving: Saving) -> Text:
    """Confirms the draft and attaches its waiting photo; returns what to tell the person."""
    user_id, draft_id = saving.user_id, saving.draft_id
    entry = await context.client.confirm(user_id, draft_id, offered_tips(context))
    if entry.get("status") != "saved":
        return layout.gone_card(entry, saving.lines, saving.chat)
    file_id = context.photos.pop(draft_id, None)
    if file_id is None:
        return _with_tip(layout.saved_card(entry, False, saving.lines), entry, saving)
    attached = await _attach_photo(bot, context, user_id, entry, file_id)
    if attached is not None and attached.is_success:
        return _with_tip(layout.saved_card(entry, True, saving.lines), entry, saving)
    # Refused (the day's quota or the disk's floor, D68; the plan's photos for the month,
    # D129) or lost: the entry still counts.
    refused = photo_refused_line(refusal_of(attached), saving.lines, saving.language)
    said = refused or saving.lines.photo_not_kept
    return Text(layout.saved_card(entry, False, saving.lines), "\n\n", said)


def _with_tip(card: Text, entry: JsonObject, saving: Saving) -> Text:
    """The saved card with Ava's tip under it, if she sent one (D152). A card with a photo
    notice gets none: one extra line is enough."""
    tip = telegram_tip_line(entry.get("tip"), saving.language, saving.lines)
    return card if tip is None else Text(card, "\n\n", tip)


async def _attach_photo(
    bot: Bot, context: BotContext, user_id: str, entry: JsonObject, file_id: str
) -> httpx.Response | None:
    """Yosan's answer to the photo (refusals and failures come back as 4xx and 5xx), or
    None when Telegram had no photo to download."""
    downloaded = await bot.download(file_id)
    if downloaded is None:
        return None
    return await context.client.attach(user_id, entry, Upload(downloaded.read()))


async def on_save(
    callback: CallbackQuery,
    bot: Bot,
    context: BotContext,
    callback_data: SaveDraft,
    tapped: Tapped,
) -> None:
    saving = saving_of(callback, tapped, callback_data.draft_id)
    text = await _save(bot, context, saving)
    await tapped.shown.edit_text(**sendable(text))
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
    gone = layout.gone_card(dropped, lines, on_telegram(callback.from_user))
    await tapped.shown.edit_text(**sendable(not_saved if is_dropped else gone))
    await callback.answer()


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
        prompt = agreement.AgreementPrompt(
            invite_token or None, is_offer_told=context.is_offer_told
        )
        await agreement.show_agreement(message, who, context.client, context.web_url, prompt)
        await callback.answer()
        return
    if person.status == DECLINED:
        # On the blocked list (D91): nothing was registered and nothing is said; an old
        # agreement message's buttons just go.
        await message.edit_reply_markup(reply_markup=None)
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
    # A command while the bot waits for an amount or a name goes to its own handler; the
    # next plain text is the amount or the name.
    router.message(StateFilter(Editing.amount), F.text, ~F.text.startswith("/"))(
        on_corrected_amount
    )
    router.message(StateFilter(Editing.name), F.text, ~F.text.startswith("/"))(on_new_name)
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
    approved.callback_query(ShowCategories.filter())(own_categories.on_categories)
    approved.callback_query(PickOwnCategory.filter())(own_categories.on_own_category)
    approved.callback_query(NewCategory.filter())(own_categories.on_new_category)
    approved.message(
        StateFilter(own_categories.NamingCategory.name), F.text, ~F.text.startswith("/")
    )(own_categories.on_category_name)
    approved.callback_query(PickCategory.filter())(on_category)
    approved.callback_query(EditAmount.filter())(on_edit)
    approved.callback_query(EditRupiahAmount.filter())(on_edit)
    approved.callback_query(RenameDraft.filter())(on_rename)
    approved.callback_query(RateAnswer.filter())(answers.on_rate)
    approved.callback_query(QuickAsk.filter())(answers.on_quick)
    approved.callback_query(ConnectWhatsApp.filter())(on_connect_whatsapp)
    router.include_router(approved)
    return router
