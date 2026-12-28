"""Who decides what, from Telegram buttons (2.2, D78, D79).

- A newcomer is let in at once (open sign-up). The admin hears of each one, with a Block
  button for abuse: the account shuts, its web sessions end, and its data is deleted a
  week later unless the admin unblocks it on the admin page (D91).
- Only the admin makes a business, and it works at once (D105). A business made before
  that waited for the admin, whose Approve or Decline on its notice still lands here.
- Someone opening an invite link waits for that business's owner, who gets the notice in
  their own language with Approve and Decline.

Admin taps are checked against the admin's Telegram id here, and Ava checks the admin key
the bot sends (AVA_ADMIN_KEY). An owner's tap is checked by Ava: it decides only for the
owner of that approved business. Telegram caps a button's data at 64 bytes, so ids travel
as 22-character base64url strings rather than 36-character UUIDs.
"""

import base64
import uuid
from datetime import datetime

from aiogram import Bot, Router
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, User

from ava_client import Person
from ava_client.people import JoinJson
from bot import replies
from bot.decision_lines import decision_lines_for, decision_lines_in
from bot.limit_lines import refusal_of
from bot.people import BotContext, known_user

FORBIDDEN = 403
NOT_FOUND = 404
CONFLICT = 409


def short_id(full: str) -> str:
    """A UUID in 22 characters, so two fit in one button's data."""
    return base64.urlsafe_b64encode(uuid.UUID(full).bytes).decode().rstrip("=")


def full_id(short: str) -> str:
    return str(uuid.UUID(bytes=base64.urlsafe_b64decode(short + "==")))


class BlockPerson(CallbackData, prefix="block"):
    user: str  # short_id


class DecideBusiness(CallbackData, prefix="biz"):
    business: str  # short_id
    approve: bool


class DecideJoiner(CallbackData, prefix="joiner"):
    business: str  # short_id
    member: str  # short_id
    approve: bool


def _row(*buttons: tuple[str, CallbackData]) -> InlineKeyboardMarkup:
    keys = [InlineKeyboardButton(text=text, callback_data=data.pack()) for text, data in buttons]
    return InlineKeyboardMarkup(inline_keyboard=[keys])


def block_button(user_id: str) -> InlineKeyboardMarkup:
    return _row((replies.BLOCK_BUTTON, BlockPerson(user=short_id(user_id))))


def joiner_buttons(business_id: str, member_id: str, language: str | None) -> InlineKeyboardMarkup:
    lines = decision_lines_in(language)
    business, member = short_id(business_id), short_id(member_id)
    return _row(
        (lines.let_in, DecideJoiner(business=business, member=member, approve=True)),
        (lines.turn_down, DecideJoiner(business=business, member=member, approve=False)),
    )


async def tell_admin_of_newcomer(bot: Bot, who: User, person: Person, context: BotContext) -> None:
    """The first time someone accepts, the admin, and only the admin, hears who it is."""
    if not person.is_new or person.user_id is None or context.admin_telegram_id is None:
        return
    notice = replies.newcomer_notice(who.full_name, who.username, who.id, person.user_id)
    markup = block_button(person.user_id)
    await bot.send_message(context.admin_telegram_id, notice, parse_mode=None, reply_markup=markup)


async def ask_to_join(bot: Bot, context: BotContext, who: User, person: Person, token: str) -> str:
    """Someone with an invite link asks to join its business; returns the reply (D23).

    The business's owner is told when the request is new, with buttons to decide.
    """
    lines = replies.lines_for(who)
    if person.user_id is None:
        return lines.invite_invalid
    joined = await context.client.join(person.user_id, token, who.full_name, who.username)
    if joined.get("is_new"):
        await _tell_owner(bot, joined, who, person.user_id)
    join_replies = {
        "requested": lines.join_requested,
        "already_member": lines.already_member,
        "invites_off": lines.invites_off,  # a business made since plans started (D131)
    }
    return join_replies.get(str(joined.get("status")), lines.invite_invalid)


async def _tell_owner(bot: Bot, joined: JoinJson, who: User, member_id: str) -> None:
    owner, business_id = joined.get("owner_telegram_id"), joined.get("business_id")
    if not isinstance(owner, int) or not isinstance(business_id, str):
        return  # an owner without Telegram decides on the web
    language = joined.get("owner_language")
    language = language if isinstance(language, str) else None
    notice = decision_lines_in(language).join_notice.format(
        name=who.full_name, business=joined.get("business_name") or ""
    )
    markup = joiner_buttons(business_id, member_id, language)
    # Plain text: the name is whatever the joiner typed.
    await bot.send_message(owner, notice, parse_mode=None, reply_markup=markup)


async def _settle(callback: CallbackQuery, answer: str, is_done: bool) -> None:
    """The buttons go once the decision is made, so a second tap can't look like a new one."""
    await callback.answer(answer)
    if is_done and isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(answer)


def _admin_headers(callback: CallbackQuery, context: BotContext) -> dict[str, str] | None:
    """The admin key for an admin's tap; None for anyone else, or with no key set."""
    if context.admin_key is None or callback.from_user.id != context.admin_telegram_id:
        return None
    return {"X-Admin-Key": context.admin_key}


async def on_block(
    callback: CallbackQuery, callback_data: BlockPerson, context: BotContext
) -> None:
    headers = _admin_headers(callback, context)
    if headers is None:
        await callback.answer(replies.ADMIN_ONLY)
        return
    # The admin's own account, so Ava can refuse a Block aimed at it (D91).
    body = {"actor_user_id": await known_user(callback.from_user, context)}
    path = f"/v1/admin/people/{full_id(callback_data.user)}/block"
    answer = await context.client.call("POST", path, body=body, extra_headers=headers)
    if answer.status_code == CONFLICT:
        await callback.answer(replies.OWN_ACCOUNT)
        return
    if answer.status_code == NOT_FOUND:
        await _settle(callback, replies.ALREADY_BLOCKED, True)
        return
    answer.raise_for_status()
    delete_after = datetime.fromisoformat(answer.json()["delete_after"])
    await _settle(callback, replies.blocked(delete_after), True)


async def on_business(
    callback: CallbackQuery, callback_data: DecideBusiness, context: BotContext
) -> None:
    headers = _admin_headers(callback, context)
    if headers is None:
        await callback.answer(replies.ADMIN_ONLY)
        return
    path = f"/v1/admin/approvals/businesses/{full_id(callback_data.business)}"
    body = {"approve": callback_data.approve}
    answer = await context.client.call("POST", path, body=body, extra_headers=headers)
    if answer.status_code == NOT_FOUND:
        await _settle(callback, replies.ALREADY_DECIDED, True)
        return
    answer.raise_for_status()
    done = replies.BUSINESS_APPROVED if callback_data.approve else replies.BUSINESS_DECLINED
    await _settle(callback, done, True)


async def on_joiner(
    callback: CallbackQuery, callback_data: DecideJoiner, context: BotContext
) -> None:
    lines = decision_lines_for(callback.from_user)
    owner_id = await known_user(callback.from_user, context)
    if owner_id is None:
        await callback.answer(lines.not_owner)
        return
    business, member = full_id(callback_data.business), full_id(callback_data.member)
    body = {"approve": callback_data.approve, "user_id": owner_id}
    path = f"/v1/businesses/{business}/members/{member}"
    answer = await context.client.call("POST", path, body=body)
    if refusal_of(answer).get("reason") == "invites_off":
        await callback.answer(lines.joining_closed)  # the buttons stay, to decline (D131)
        return
    if answer.status_code == FORBIDDEN:
        await callback.answer(lines.not_owner)
        return
    if answer.status_code == NOT_FOUND:
        await _settle(callback, lines.already_decided, True)
        return
    answer.raise_for_status()
    done = lines.let_in_done if callback_data.approve else lines.turned_down_done
    await _settle(callback, done, True)


def decisions_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    router = Router(name="decisions")
    router.callback_query(BlockPerson.filter())(on_block)
    router.callback_query(DecideBusiness.filter())(on_business)
    router.callback_query(DecideJoiner.filter())(on_joiner)
    return router
