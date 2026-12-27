"""The sign-in notice's "Not me" button: it signs the person out everywhere (2.2). A password
notice (a reset or a change on Account, D92) has its own "Not me", which also removes the
password; the email stays, so the real owner signs in with a code and sets a new one. An
email notice's "Not me" removes that email and its password too (bug 138b). A WhatsApp
notice's (bug 138d, sent by the WhatsApp service as the chat connects) disconnects that
WhatsApp: its button names the connection, so an old one never cuts off a newer WhatsApp.

The web back end sends the notice on each new web sign-in (web/signin_notice.py), with
this button under it. Whoever taps it is the chat's own person, so the tap needs no data:
Ava sets their "signed out before" time and every web session ends (ava/signin/web_sessions.py).
It works for anyone Ava knows, whatever their status, since ending sessions only protects.
"""

from typing import Literal

from aiogram import Router
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.people import BotContext
from bot.signin_lines import SigninLines, signin_lines_for

# What a "Not me" asks Ava to do: end every session, or also remove the password (D92).
type NotMeAction = Literal["sessions/end", "password/not-me", "email/not-me"]


class NotMe(CallbackData, prefix="notme"):
    """Carries nothing: the person is whoever taps."""


class NotMePassword(CallbackData, prefix="notmepw"):
    """Under a password notice; carries nothing, like NotMe."""


class NotMeWhatsApp(CallbackData, prefix="notmewa"):
    """Under a WhatsApp notice: the connection it was about, as its moment in microseconds
    (ava/whatsapp/owner_telegram.py: connection_mark)."""

    connection_mark: int


class NotMeEmail(CallbackData, prefix="notmeem"):
    """Under an email notice; carries nothing, like NotMe: it removes the email on the
    account when tapped."""


def not_me_button(lines: SigninLines) -> InlineKeyboardMarkup:
    button = InlineKeyboardButton(text=lines.not_me, callback_data=NotMe().pack())
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


def not_me_password_button(lines: SigninLines) -> InlineKeyboardMarkup:
    button = InlineKeyboardButton(text=lines.reset_not_me, callback_data=NotMePassword().pack())
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


def not_me_email_button(lines: SigninLines) -> InlineKeyboardMarkup:
    button = InlineKeyboardButton(text=lines.email_not_me, callback_data=NotMeEmail().pack())
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


async def on_not_me(callback: CallbackQuery, context: BotContext) -> None:
    await _answer_not_me(
        callback, context, "sessions/end", signin_lines_for(callback.from_user).signed_out
    )


async def on_not_me_password(callback: CallbackQuery, context: BotContext) -> None:
    lines = signin_lines_for(callback.from_user)
    await _answer_not_me(callback, context, "password/not-me", lines.reset_undone)


async def on_not_me_email(callback: CallbackQuery, context: BotContext) -> None:
    lines = signin_lines_for(callback.from_user)
    await _answer_not_me(callback, context, "email/not-me", lines.email_undone)


def not_me_whatsapp_button(lines: SigninLines, connection_mark: int) -> InlineKeyboardMarkup:
    data = NotMeWhatsApp(connection_mark=connection_mark).pack()
    button = InlineKeyboardButton(text=lines.whatsapp_not_me, callback_data=data)
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


async def on_not_me_whatsapp(
    callback: CallbackQuery, callback_data: NotMeWhatsApp, context: BotContext
) -> None:
    lines = signin_lines_for(callback.from_user)
    who = callback.from_user
    person = await context.client.person(who.id, who.full_name, who.username)
    answer = lines.whatsapp_undone
    if person.user_id is not None:
        body = {"connection_mark": callback_data.connection_mark}
        path = f"/v1/people/{person.user_id}/whatsapp/not-me"
        ava_answer = await context.client.call("POST", path, body=body)
        ava_answer.raise_for_status()
        if ava_answer.json()["outcome"] == "already_gone":
            answer = lines.whatsapp_already_gone
    await _say_done(callback, answer)


async def _answer_not_me(
    callback: CallbackQuery, context: BotContext, action: NotMeAction, answer: str
) -> None:
    """Calls Ava's `action` for the person who tapped, then says `answer`."""
    who = callback.from_user
    person = await context.client.person(who.id, who.full_name, who.username)
    if person.user_id is not None:
        ava_answer = await context.client.call("POST", f"/v1/people/{person.user_id}/{action}")
        ava_answer.raise_for_status()
    await _say_done(callback, answer)


async def _say_done(callback: CallbackQuery, answer: str) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        # The button goes, so a second tap can't look like it did something new.
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(answer)


def signin_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    router = Router(name="sign-in")
    router.callback_query(NotMe.filter())(on_not_me)
    router.callback_query(NotMePassword.filter())(on_not_me_password)
    router.callback_query(NotMeEmail.filter())(on_not_me_email)
    router.callback_query(NotMeWhatsApp.filter())(on_not_me_whatsapp)
    return router
