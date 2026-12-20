"""What Yosan answers to one WhatsApp message (D69): the replies, never a message of its own.

1. "HUBUNGKAN <code>" and the "ya" after it connect the chat (connecting.py).
2. Otherwise Ava says who the chat is. A chat no account connected hears how to connect; a
   declined person hears nothing; a pending one "still waiting"; someone who owes a newer
   agreement is sent to accept it on the web or Telegram, where its text is shown.
3. A WhatsApp-only person's first message of the day brings yesterday's summary (W6).
4. Then the message itself: a typed word, a photo, a number picking an amount, an entry,
   or a question (drafts.py, answers.py).

`handle` returns the replies; only the webhook sends them, after an inbound message, so
Yosan never starts a chat (W1).
"""

from dataclasses import replace
from typing import Any

import httpx

from ava.whatsapp_people import WebWay
from bot import replies
from bot.daily_summary import summary_message
from whatsapp import connecting, drafts
from whatsapp.answers import answer
from whatsapp.context import ChatContext, Voice, voice_for
from whatsapp.formatting import as_whatsapp
from whatsapp.gateway import IncomingMessage, Sender
from whatsapp.words import Typed, Word, read_word

# Choices are numbered 1 to 9 at most, so a bare number up to 9 is a choice, never an amount.
LARGEST_CHOICE_NUMBER = 9


async def handle(context: ChatContext, message: IncomingMessage, sender: Sender) -> list[str]:
    typed = read_word(message.text)
    if typed is not None and typed.word is Word.CONNECT:
        return await connecting.claim(context, typed, sender)
    if _is_yes(typed) and context.state.is_asked_to_connect(sender.whatsapp_id):
        assert typed is not None
        return await connecting.confirm(context, sender, Voice(typed.language))
    context.state.forget_connect(sender.whatsapp_id)  # anything else closes the question
    person = await context.whatsapp.person(sender.whatsapp_id, sender.phone)
    if person["user_id"] is None:
        return await _not_connected(context, sender, typed)
    voice = voice_for(person.get("language"), WebWay(person["web_way"]))
    held_back = _held_back(context, person, voice)
    if held_back is not None:
        return held_back
    summary = await _first_summary(context, person, voice)
    return summary + await _answer(context, str(person["user_id"]), message, typed, voice)


def _is_yes(typed: Typed | None) -> bool:
    return typed is not None and typed.word is Word.YES


async def _not_connected(context: ChatContext, sender: Sender, typed: Typed | None) -> list[str]:
    """A "ya" may still finish a connect the service forgot it asked (after a restart)."""
    if _is_yes(typed):
        confirmed = await context.whatsapp.confirm(sender.whatsapp_id)
        if confirmed["http_status"] != connecting.GONE:
            person = await context.whatsapp.person(sender.whatsapp_id, sender.phone)
            return [voice_for(person.get("language")).own.connected]
    return connecting.stranger(context, sender, typed)


def _held_back(context: ChatContext, person: dict[str, Any], voice: Voice) -> list[str] | None:
    """The one reply for someone not let in; None for someone who is."""
    if person["status"] == "declined":
        return []
    if person["status"] == "pending":
        return [voice.bot.still_waiting]
    if person["needs_agreement"]:
        return [voice.own.agreement_owed.format(link=context.web_url)]
    return None


async def _first_summary(context: ChatContext, person: dict[str, Any], voice: Voice) -> list[str]:
    """Yesterday's numbers, marked sent as they're handed over: a send that then fails loses
    one day's summary, which beats sending it twice. Ava gives none to someone with
    Telegram, whose summary comes there at their chosen time."""
    summary = await context.whatsapp.first_summary(str(person["user_id"]))
    if summary is None:
        return []
    await context.client.summary_sent(str(person["user_id"]), str(summary["day"]))
    lines = replace(voice.bot, summary_footer=voice.own.summary_footer)
    return [as_whatsapp(summary_message(summary, lines))]


async def _answer(
    context: ChatContext, user_id: str, message: IncomingMessage, typed: Typed | None, voice: Voice
) -> list[str]:
    if typed is not None:
        return await _word(context, user_id, typed.word, voice)
    if message.has_media:
        return await drafts.photo_entry(context, user_id, message, voice)
    if message.text is None:
        return []  # a sticker or a voice note: nothing to read
    picked = await _picked_amount(context, user_id, message.text, voice)
    if picked is not None:
        return picked
    draft = await drafts.draft_from(context, user_id, message)
    if draft.get("status") == "not_an_entry":
        return [await answer(context, user_id, message.text, voice)]
    return drafts.shown_draft(context, user_id, draft, voice, None)


async def _picked_amount(
    context: ChatContext, user_id: str, text: str, voice: Voice
) -> list[str] | None:
    """A bare number while Yosan asks which amount: the choice, or the choices again for a
    small number past them ("3" of two would be an entry of Rp 3). None for anything else,
    so a large number is an entry, as a typed number is on Telegram."""
    open_draft = context.state.drafts.get(user_id)
    number = text.strip()
    if open_draft is None or not open_draft.amount_choices or not number.isdigit():
        return None
    if 1 <= int(number) <= len(open_draft.amount_choices):
        return await drafts.pick_amount(context, user_id, int(number), open_draft, voice)
    if int(number) <= LARGEST_CHOICE_NUMBER:
        return [open_draft.choices_text]
    return None


async def _word(context: ChatContext, user_id: str, word: Word, voice: Voice) -> list[str]:
    if word is Word.YES:
        return await drafts.save(context, user_id, voice)
    if word in (Word.EDIT, Word.CANCEL):
        return await drafts.drop(context, user_id, voice, is_rewrite=word is Word.EDIT)
    if word is Word.WEB:
        return [await _signin_link(context, user_id, voice)]
    return [_help(voice)]


def _help(voice: Voice) -> str:
    """The typed words; "web" only for someone it can give a link to (bug 62's rule)."""
    words = {each.value: voice.word(each) for each in (Word.YES, Word.EDIT, Word.CANCEL)}
    help_text = voice.own.help.format(**words)
    if not voice.has_web_link:
        return help_text
    return help_text + "\n" + voice.own.help_web.format(web=voice.word(Word.WEB))


async def _signin_link(context: ChatContext, user_id: str, voice: Voice) -> str:
    """The same one-time link and code as Telegram's /web (D30, D77). Ava makes links only
    for people with Telegram, so an email account is pointed to the web's email sign-in
    (D86), and someone with neither is told where links come from."""
    if voice.web_way is WebWay.EMAIL:
        return voice.own.web_by_email.format(url=context.web_url)
    if voice.web_way is WebWay.NONE:
        return voice.own.web_needs_telegram
    try:
        link = await context.client.signin_link(user_id)
    except httpx.HTTPStatusError:
        return voice.own.web_needs_telegram
    return replies.signin_link(context.web_url, link, voice.bot)  # the link and its code
