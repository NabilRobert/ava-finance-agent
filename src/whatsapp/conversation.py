"""What Yosan answers to one WhatsApp message (D69): the replies, never a message of its own.

1. "HUBUNGKAN <code>" and the "ya" after it connect the chat (connecting.py); "setuju" (or
   "ya") after the agreement accepts it (signing_up.py, D89).
2. Otherwise Ava says who the chat is. A chat no account connected is shown the agreement,
   to sign up in the chat. Someone with an account may delete or undo (commands.py). A
   declined person hears nothing; a pending one "still waiting"; one whose deletion waits
   how to undo it; someone who owes a newer agreement is shown it here.
3. A WhatsApp-only person's message brings what the bot would have pushed: yesterday's
   summary with the first message of the day (W6), and the notices Ava kept for them
   (due_notices.py).
4. Then the message itself: a report being written ("lapor", reporting.py, D98), the first
   setup's answer after a chat sign-up (first_setup.py, D43), a message past Ava's
   limit, a typed word (help lists them all, help_list.py), a photo, an
   edit after "ubah" (draft_editing.py, D109), a number picking an amount, an entry, or a
   question (drafts.py, answers.py).

`handle` returns the replies; only the webhook sends them, after an inbound message, so
Yosan never starts a chat (W1).
"""

from ava.request.request_fields import MAX_MESSAGE_CHARS
from ava_client.whatsapp import ChatPersonJson, is_connected
from bot.report_lines import report_lines_in, too_long_line
from whatsapp import (
    assets,
    commands,
    connecting,
    draft_editing,
    first_setup,
    newcomer_guide,
    not_me,
    plain_message,
    plan_messages,
    ratings,
    reporting,
    settings_change,
    signing_up,
    usernames,
)
from whatsapp.answers import Question, answer, quick_question
from whatsapp.assets import AsSpending
from whatsapp.chat_state import AgreementShown
from whatsapp.context import ChatContext, Voice, voice_for
from whatsapp.gateway import IncomingMessage, Sender
from whatsapp.help_list import help_text
from whatsapp.holding_drafts import AssetTurn
from whatsapp.rating_line import with_rating_line
from whatsapp.reply import Reply, with_what_is_owed
from whatsapp.web_link import signin_link
from whatsapp.words import Typed, Word, read_open_word


async def handle(context: ChatContext, message: IncomingMessage, sender: Sender) -> Reply:
    # A photo's caption is the entry it belongs to, never a word, as on Telegram: read as a
    # word, a receipt captioned "simpan" saved the older draft and was dropped (bug 131).
    typed = None if message.has_media else read_open_word(message.text, context.is_assets_open)
    ratings.forget_unless_rating(context, message)
    answered = await _answer_to_a_question(context, typed, sender)
    if answered is not None:
        context.state.sign_ups.take(message)  # "ya" answered something newer
        return Reply(answered)
    person = await context.whatsapp.person(sender.whatsapp_id, sender.phone)
    if not is_connected(person):
        return Reply(await _not_connected(context, message, sender, typed, person.get("status")))
    voice = voice_for(person.get("language"))
    if person["status"] != "approved":  # blocked or waiting: not even the delete words (bug 71)
        return Reply([] if person["status"] == "declined" else [voice.bot.still_waiting])
    user_id = str(person["user_id"])
    left = await commands.leaving(context, user_id, typed, voice)
    if left is not None:
        context.state.take_agreement(sender.whatsapp_id)  # "ya" now answers this (bug 70)
        context.state.assets.forget_question(user_id)
        context.state.sign_ups.take(message)
        return Reply(left)
    held_back = await _held_back(context, sender, person, voice)
    if held_back is not None:
        context.state.sign_ups.take(message)
        return Reply(held_back)
    context.state.take_agreement(sender.whatsapp_id)  # let in: a later "ya" saves a draft
    # Read before the reply, since the setup's last answer closes it (bug 155).
    is_in_setup = first_setup.is_setting_up(context, user_id)
    # Answered before the notices are handed over, though shown after them: a notice opens
    # its question ("bukan saya") for the next message, never for the one that brought it.
    answered = await _answered(context, person, message, typed, voice)
    invitations = context.state.invitations
    answered = with_rating_line(invitations, person, message.chat_id, answered, voice.language)
    return await with_what_is_owed(context, person, answered, voice, is_in_setup)


async def _answered(
    context: ChatContext,
    person: ChatPersonJson,
    message: IncomingMessage,
    typed: Typed | None,
    voice: Voice,
) -> list[str]:
    """The kind line before anything (D156), then "username citra" (D144); any open
    question stays open for the next message. Then the reply to anything else."""
    user_id = str(person["user_id"])
    kind_line_first = await plain_message.answer_kind_line_first(context, user_id, message, voice)
    if kind_line_first is not None:
        return kind_line_first
    about_username = await usernames.reply_about_username(context, user_id, message, voice)
    if about_username is not None:
        return about_username
    return await _reply(context, person, message, typed, voice)


async def _reply(
    context: ChatContext,
    person: ChatPersonJson,
    message: IncomingMessage,
    typed: Typed | None,
    voice: Voice,
) -> list[str]:
    """The reply to a let-in person's message: a plan's code or proof (D133, D134), a thumb
    on the answer just above it, then an
    open question's answer (a report, the first setup, a settings change), before drafts,
    amounts and entries; then the rest."""
    user_id = str(person["user_id"])
    # A plan's code, or the answer to "is this the proof?", before any older question.
    answered = await plan_messages.reply_first(context, user_id, message, typed, voice)
    if answered is None:
        answered = await ratings.rate_last_answer(context, person, message, voice)
    if answered is None:
        answered = await reporting.reply_in_report(context, user_id, message, typed, voice)
    if answered is None:
        answered = await first_setup.reply_in_setup(context, user_id, message, typed)
    if answered is None:
        answered = await settings_change.reply_in_settings(context, user_id, message, typed)
    if answered is None:  # a message past Ava's limit is told so, whatever it is
        answered = _too_long(message, voice)
    if answered is None and typed is not None and typed.word is Word.SETTINGS:
        answered = [settings_change.start_settings(context, user_id, person, voice)]
    if answered is not None:
        # Any other message closes an asset question, so a later "ya" can't answer it.
        context.state.assets.forget_question(user_id)
        return answered
    about_assets = await assets.reply_about_assets(
        AssetTurn(context, user_id, message, voice), typed
    )
    if isinstance(about_assets, AsSpending):  # "beli emas 1jt", and they said spending
        return await plain_message.draft_or_question(context, user_id, about_assets.message, voice)
    if about_assets is not None:
        return about_assets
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
    assert typed is not None  # _accepting gives an agreement only for a typed word
    connected = await connecting.confirm_held_claim(context, sender, Voice(typed.language))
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
        connected = await connecting.confirm_held_claim(context, sender, Voice(typed.language))
        if connected is not None:
            return connected
    if not context.limits.strangers.may_reply(sender.whatsapp_id):
        return []  # the bot's newcomer limit: past it, strangers hear nothing
    language = newcomer_guide.stranger_language(
        context.state, sender.whatsapp_id, typed, message.text
    )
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


def _too_long(message: IncomingMessage, voice: Voice) -> list[str] | None:
    """Past Ava's limit its draft route answers 422 and nothing would be sent, so it's said
    before an edit, an amount pick or a draft reads it (bug hunt 113). None: short enough."""
    if message.text is None:
        return None
    too_long = too_long_line(message.text, MAX_MESSAGE_CHARS, report_lines_in(voice.language))
    return None if too_long is None else [too_long]


async def _answer(
    context: ChatContext, user_id: str, message: IncomingMessage, typed: Typed | None, voice: Voice
) -> list[str]:
    quick = None if typed is None else quick_question(typed.word, voice)
    if quick is not None:  # "sisa", "bulan ini": a quick question (D125)
        question = Question(quick, message.request_key("ask"), message.chat_id)
        return [await answer(context, user_id, question, voice)]  # short: no length check
    if typed is not None:  # "lapor" gets here only while reports are off: it gets help
        return await _word(context, user_id, typed.word, voice, message.request_key("draft"))
    return await plain_message.answer_plain(context, user_id, message, voice)


async def _word(
    context: ChatContext, user_id: str, word: Word, voice: Voice, key: str
) -> list[str]:
    """A typed word; `key` is the message's own idempotency key, for a word Ava is asked."""
    if word in draft_editing.DRAFT_WORDS:
        return await draft_editing.answer_draft_word(context, user_id, word, voice, key)
    if word is Word.WEB:
        return await signin_link(context, user_id, voice)
    if word is Word.NOT_ME:
        return await not_me.answer_not_me(context, user_id, voice)
    command = await commands.answer_command(context, user_id, word, voice)
    if command is not None:
        return command
    is_plans_on = await plan_messages.is_plans_on(context, user_id, voice)
    is_open = (context.is_reports_on, context.is_assets_open, is_plans_on)
    return [help_text(voice, *is_open, context.support_email)]
