"""What Yosan answers to one WhatsApp message (D69): the replies, never a message of its own.

1. "HUBUNGKAN <code>" and the "ya" after it connect the chat (connecting.py); "setuju" (or
   "ya") after the agreement accepts it (signing_up.py, D89).
2. Otherwise Ava says who the chat is. A chat no account connected is shown the agreement,
   to sign up in the chat. Someone with an account may delete or undo (commands.py). A
   declined person hears nothing; a pending one "still waiting"; one whose deletion waits
   how to undo it; someone who owes a newer agreement is shown it here.
3. A WhatsApp-only person's message brings what the bot would have pushed: yesterday's
   summary with the first message of the day (W6), the admin's fixes (D89), fixed
   replies to their reports (D98) and changed terms (D106).
4. Then the message itself: a report being written ("lapor", reporting.py, D98), the first
   setup's answer after a chat sign-up (first_setup.py, D43), a message past Ava's
   limit, a typed word (help lists them all, help_list.py), a photo, an
   edit after "ubah" (draft_editing.py, D109), a number picking an amount, an entry, or a
   question (drafts.py, answers.py).

`handle` returns the replies; only the webhook sends them, after an inbound message, so
Yosan never starts a chat (W1).
"""

from dataclasses import replace

import httpx

from ava.request.request_fields import MAX_MESSAGE_CHARS
from ava_client.whatsapp import ChatPersonJson, is_connected
from bot import replies
from bot.daily_summary import summary_message
from bot.fix_notice import fix_notice
from bot.report_lines import question_too_long, reply_notice, report_lines_in, too_long_line
from whatsapp import (
    commands,
    connecting,
    draft_editing,
    drafts,
    first_setup,
    newcomer_guide,
    password_notice,
    reporting,
    settings_change,
    signing_up,
)
from whatsapp.answers import Question, answer, quick_question
from whatsapp.chat_state import AgreementShown
from whatsapp.choice_numbers import read_choice_number
from whatsapp.context import ChatContext, Voice, voice_for
from whatsapp.formatting import as_whatsapp
from whatsapp.gateway import IncomingMessage, Sender
from whatsapp.help_list import help_text
from whatsapp.name_wait import Sent
from whatsapp.words import LARGEST_CHOICE_NUMBER, Typed, Word, read_word


async def handle(context: ChatContext, message: IncomingMessage, sender: Sender) -> list[str]:
    # A photo's caption is the entry it belongs to, never a word, as on Telegram: read as a
    # word, a receipt captioned "simpan" saved the older draft and was dropped (bug 131).
    typed = None if message.has_media else read_word(message.text)
    answered = await _answer_to_a_question(context, typed, sender)
    if answered is not None:
        return answered
    person = await context.whatsapp.person(sender.whatsapp_id, sender.phone)
    if not is_connected(person):
        return await _not_connected(context, message, sender, typed, person.get("status"))
    voice = voice_for(
        person.get("language"), bool(person["has_web_link"]), bool(person["has_email"])
    )
    if person["status"] != "approved":  # blocked or waiting: not even the delete words (bug 71)
        return [] if person["status"] == "declined" else [voice.bot.still_waiting]
    user_id = str(person["user_id"])
    left = await commands.leaving(context, user_id, typed, voice)
    if left is not None:
        context.state.take_agreement(sender.whatsapp_id)  # "ya" now answers this (bug 70)
        return left
    held_back = await _held_back(context, sender, person, voice)
    if held_back is not None:
        return held_back
    context.state.take_agreement(sender.whatsapp_id)  # let in: a later "ya" saves a draft
    # Answered before the notices are handed over, though shown after them: a notice opens
    # its question ("bukan saya") for the next message, never for the one that brought it.
    answered = await _reply(context, person, message, typed, voice)
    pushed = await _first_summary(context, person, voice) + await _due_notices(
        context, user_id, voice
    )
    return pushed + password_notice.without_unasked_under_notice(answered, pushed, voice)


async def _reply(
    context: ChatContext,
    person: ChatPersonJson,
    message: IncomingMessage,
    typed: Typed | None,
    voice: Voice,
) -> list[str]:
    """The reply to a let-in person's message: an open question's answer first (a report, the
    first setup, a settings change), before drafts, amounts and entries; then the rest."""
    user_id = str(person["user_id"])
    answered = await reporting.reply_in_report(context, user_id, message, typed, voice)
    if answered is None:
        answered = await first_setup.reply_in_setup(context, user_id, message, typed)
    if answered is None:
        answered = await settings_change.reply_in_settings(context, user_id, message, typed)
    if answered is None:  # a message past Ava's limit is told so, whatever it is
        answered = _too_long(message, voice)
    if answered is not None:
        return answered
    if typed is not None and typed.word is Word.SETTINGS:  # needs the person's values now
        return [settings_change.start_settings(context, user_id, person, voice)]
    closed = settings_change.close_for_entry(context, user_id, message, typed)
    return closed + await _answer(context, user_id, message, typed, voice)


async def _answer_to_a_question(
    context: ChatContext, typed: Typed | None, sender: Sender
) -> list[str] | None:
    """A connect code, or the answer to what Yosan just asked this chat: connect it, or
    accept the agreement it was shown. None for anything else."""
    if typed is not None and typed.word is Word.CONNECT:
        return await connecting.claim(context, typed, sender)
    if _is_yes(typed) and context.state.is_asked_to_connect(sender.whatsapp_id):
        assert typed is not None
        return await connecting.confirm(context, sender, Voice(typed.language))
    context.state.forget_connect(sender.whatsapp_id)  # anything else closes the question
    shown = _accepting(context, sender, typed)
    if shown is None:
        return None
    # "setuju" too, so a chat that sent a code never opens a second account (bug hunt 112).
    connected = await connecting.confirm_held_claim(context, sender)
    if connected is not None:
        return connected
    return await signing_up.accept(context, sender, shown)


def _is_yes(typed: Typed | None) -> bool:
    return typed is not None and typed.word is Word.YES


def _accepting(context: ChatContext, sender: Sender, typed: Typed | None) -> AgreementShown | None:
    """The agreement this chat was shown, when this message accepts it."""
    if typed is None or typed.word not in (Word.AGREE, Word.YES):
        return None
    return signing_up.take_shown_agreement(context, sender)


async def _not_connected(
    context: ChatContext,
    message: IncomingMessage,
    sender: Sender,
    typed: Typed | None,
    status: str | None,
) -> list[str]:
    """A chat no account owns: a "ya" or "setuju" may still finish a connect, else the
    newcomer guide with the agreement. One that belonged to a deleted blocked person (D91)
    hears nothing and uses no share."""
    if status == "declined":
        return []
    if typed is not None and typed.word in (Word.YES, Word.AGREE):
        connected = await connecting.confirm_held_claim(context, sender)
        if connected is not None:
            return connected
    if not context.limits.strangers.may_reply(sender.whatsapp_id):
        return []  # the bot's newcomer limit: past it, strangers hear nothing
    language = newcomer_guide.stranger_language(context.state, sender.whatsapp_id, typed)
    has_sent_an_entry = newcomer_guide.looks_like_an_entry(message)
    return await signing_up.guide_newcomer(context, sender, language, has_sent_an_entry)


async def _held_back(
    context: ChatContext, sender: Sender, person: ChatPersonJson, voice: Voice
) -> list[str] | None:
    """The reply for an approved person not let in yet; None for someone who is. What's owed
    counts toward the newcomer limit, as on Telegram (bot/people.py): past it, silence."""
    if person["is_deleting"]:
        return [voice.sign_up.deleting_waits.format(undo=voice.word(Word.UNDO))]
    if not (person["needs_agreement"] or person["needs_terms"]):
        return None
    if not context.limits.strangers.may_reply(sender.whatsapp_id):
        return []
    if person["needs_agreement"]:
        return await signing_up.show_agreement(context, sender, voice.language, is_renewal=True)
    return await signing_up.show_terms(context, sender, voice.language)


async def _first_summary(context: ChatContext, person: ChatPersonJson, voice: Voice) -> list[str]:
    """Yesterday's numbers, marked sent as they're handed over: a send that then fails loses
    one day's summary, which beats sending it twice. Ava gives none to someone with
    Telegram, whose summary comes there at their chosen time."""
    summary = await context.whatsapp.first_summary(str(person["user_id"]))
    if summary is None:
        return []
    await context.client.summary_sent(str(person["user_id"]), str(summary["day"]))
    lines = replace(voice.bot, summary_footer=_summary_footer(voice))
    return [as_whatsapp(summary_message(summary, lines))]


def _summary_footer(voice: Voice) -> str:
    """The Account page for someone who can reach the web; the typed word otherwise."""
    if voice.has_web_link:
        return voice.own.summary_footer
    return voice.sign_up.summary_footer.format(summary_off=voice.word(Word.SUMMARY_OFF))


async def _due_notices(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    """The admin's fixes Ava kept for this person, in the bot's words, the admin's fixed
    replies to their reports (D98), a password change (D92), then the changed terms
    (D106), last as the least urgent. Only a WhatsApp-only person has any: anyone with
    Telegram was told there."""
    if voice.has_web_link:
        return []
    due = await context.whatsapp.notices(user_id)
    fixes = [
        fix_notice(voice.bot, fix["transaction_name"], dict(fix["changes"]), fix["currency"])
        for fix in due["fixes"]
    ]
    report_lines = report_lines_in(voice.language)
    answers = [
        reply_notice(report_lines, each["reference"], each["kind"], each["reply"], each["reason"])
        for each in due["report_replies"]
    ]
    password = password_notice.password_changed_lines(context, user_id, due, voice)
    # Ava writes it whole in their language, as plain text with "•" bullets: no as_whatsapp.
    terms = [] if due["terms_notice"] is None else [due["terms_notice"]]
    return fixes + answers + password + terms


def _too_long(message: IncomingMessage, voice: Voice) -> list[str] | None:
    """Past Ava's limit its draft route answers 422 and nothing would be sent, so it's said
    before an edit, an amount pick or a draft reads it (bug hunt 113). None: short enough."""
    return _past_limit(message.text, MAX_MESSAGE_CHARS, voice)


def _past_limit(text: str | None, limit: int, voice: Voice) -> list[str] | None:
    """The bot's "too long" line naming `limit`; None when the text fits (or there is none)."""
    if text is None:
        return None
    too_long = too_long_line(text, limit, report_lines_in(voice.language))
    return None if too_long is None else [too_long]


async def _answer(
    context: ChatContext, user_id: str, message: IncomingMessage, typed: Typed | None, voice: Voice
) -> list[str]:
    quick = None if typed is None else quick_question(typed.word, voice)
    if quick is not None:  # "sisa", "bulan ini": a quick question (D125)
        question = Question(quick, message.request_key("ask"), message.chat_id)
        return await _ask(context, user_id, question, voice)
    if typed is not None:  # "lapor" gets here only while reports are off: it gets help
        return await _word(context, user_id, typed.word, voice, message.request_key("draft"))
    if message.has_media:
        return await drafts.photo_entry(context, user_id, message, voice)
    if message.text is None:
        return []  # a sticker or a voice note: nothing to read
    about_draft = await _about_open_draft(context, user_id, message.text, voice)
    if about_draft is not None:
        return about_draft
    return await _entry_or_question(context, user_id, message, voice)


async def _entry_or_question(
    context: ChatContext, user_id: str, message: IncomingMessage, voice: Voice
) -> list[str]:
    """The text's draft, its name question when it's a bare amount (D112), or its answer;
    a holding is told assets aren't on WhatsApp yet (bug 134)."""
    assert message.text is not None  # the caller checked
    holding = drafts.holding_reply(message.text, voice)
    if holding is not None:
        return holding
    draft = await drafts.draft_from(context, user_id, message)
    if draft.get("status") == "not_an_entry":
        question = Question(message.text, message.request_key("ask"), message.chat_id)
        return await _ask(context, user_id, question, voice)
    return await drafts.shown_new_draft(context, user_id, draft, voice, Sent(typed=message.text))


async def _ask(context: ChatContext, user_id: str, question: Question, voice: Voice) -> list[str]:
    """A question past Ask's limit, shorter than a message's, is told so (bug hunt 115)."""
    too_long = question_too_long(question.text, report_lines_in(voice.language))
    if too_long is not None:
        return [too_long]
    return [await answer(context, user_id, question, voice)]


async def _about_open_draft(
    context: ChatContext, user_id: str, text: str, voice: Voice
) -> list[str] | None:
    """An edit after "ubah" (D109), or a number picking an amount; None for anything else."""
    edited = await draft_editing.reply_in_edit(context, user_id, text, voice)
    if edited is not None:
        return edited
    return await _picked_amount(context, user_id, text, voice)


async def _picked_amount(
    context: ChatContext, user_id: str, text: str, voice: Voice
) -> list[str] | None:
    """A bare number while Yosan asks which amount: the choice, or the choices again for a
    small number past them ("3" of two would be an entry of Rp 3). None for anything else,
    so a large number is an entry, as a typed number is on Telegram."""
    open_draft = context.state.drafts.get(user_id)
    number = read_choice_number(text.strip())
    if open_draft is None or not open_draft.amount_choices or number is None:
        return None
    if 1 <= number <= len(open_draft.amount_choices):
        return await drafts.pick_amount(context, user_id, number, open_draft, voice)
    if number <= LARGEST_CHOICE_NUMBER:
        return [open_draft.choices_text]
    return None


async def _word(
    context: ChatContext, user_id: str, word: Word, voice: Voice, key: str
) -> list[str]:
    """A typed word; `key` is the message's own idempotency key, for a word Ava is asked."""
    if word in draft_editing.DRAFT_WORDS:
        return await draft_editing.answer_draft_word(context, user_id, word, voice, key)
    if word is Word.WEB:
        return [await _signin_link(context, user_id, voice)]
    if word is Word.NOT_ME:
        return await password_notice.remove_password_after_not_me(context, user_id, voice)
    command = await commands.answer_command(context, user_id, word, voice)
    return command if command is not None else [help_text(voice, context.is_reports_on)]


async def _signin_link(context: ChatContext, user_id: str, voice: Voice) -> str:
    """The same one-time link and code as Telegram's /web (D30, D77). Ava makes links only
    for people with Telegram, so a WhatsApp-only person with an email is pointed to the
    web's email sign-in (D87), and one without is told links come through Telegram."""
    if not voice.has_web_link and voice.has_email:
        return voice.own.web_by_email.format(url=context.web_url)
    try:
        link = await context.client.signin_link(user_id)
    except httpx.HTTPStatusError:
        return voice.own.web_needs_telegram
    return replies.signin_link(context.web_url, link, voice.bot)  # the link and its code
