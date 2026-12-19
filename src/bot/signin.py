"""The sign-in notice's "Not me" button: it signs the person out everywhere (2.2).

The web back end sends the notice on each new web sign-in (web/signin_notice.py), with
this button under it. Whoever taps it is the chat's own person, so the tap needs no data:
Ava sets their "signed out before" time and every web session ends (ava/web_sessions.py).
It works for anyone Ava knows, whatever their status, since ending sessions only protects.
"""

from aiogram import Router
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.people import BotContext
from bot.signin_lines import SigninLines, signin_lines_for


class NotMe(CallbackData, prefix="notme"):
    """Carries nothing: the person is whoever taps."""


def not_me_button(lines: SigninLines) -> InlineKeyboardMarkup:
    button = InlineKeyboardButton(text=lines.not_me, callback_data=NotMe().pack())
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


async def on_not_me(callback: CallbackQuery, context: BotContext) -> None:
    who = callback.from_user
    lines = signin_lines_for(who)
    person = await context.client.person(who.id, who.full_name, who.username)
    if person.user_id is not None:
        path = f"/v1/people/{person.user_id}/sessions/end"
        ended = await context.client.call("POST", path)
        ended.raise_for_status()
    await callback.answer()
    if isinstance(callback.message, Message):
        # The button goes, so a second tap can't look like it did something new.
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(lines.signed_out)


def signin_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    router = Router(name="sign-in")
    router.callback_query(NotMe.filter())(on_not_me)
    return router
