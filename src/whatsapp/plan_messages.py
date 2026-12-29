"""A plan in the WhatsApp chat (D132 to D134): the code, "paket", and the photo of a proof.

bot/plan_chat.py decides and words the answers, for both chats. This is WhatsApp's side:
typed words where Telegram has buttons, and photos fetched from WAHA only once they are
known to be a proof. The rules are Telegram's (bot/plan_messages.py).
"""

import logging
from typing import Final

import httpx

from ava.parsing.payment_words import read_caption
from ava.parsing.plan_questions import PlanMessage, PlanQuestion, PlanTopic, read_plan_message
from ava_client import Upload
from bot import plan_chat
from bot.plan_answer_values import ChatWords
from bot.plan_answers import AnswerRules, answer_plan_message
from bot.plan_chat import PlanChat
from bot.plan_menu import reply_texts
from whatsapp import drafts, plan_sign_up
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import IncomingMessage, MediaUnavailableError
from whatsapp.plan_sign_up import PlanTurn
from whatsapp.plan_sign_up_lines import sign_up_here
from whatsapp.plan_state import ProofQuestion
from whatsapp.words import Typed, Word, is_no

log = logging.getLogger(__name__)
# Answered by signing up here in the chat (D148); any other topic in bot/plan_chat.py.
SIGN_UP_TOPICS: Final = (PlanTopic.SIGN_UP, PlanTopic.RENEW)


def _chat(context: ChatContext, user_id: str, voice: Voice) -> PlanChat:
    here = sign_up_here(voice.language)
    return PlanChat(context.client, user_id, voice.language, voice.word(Word.WEB), here)


async def is_plans_on(context: ChatContext, user_id: str, voice: Voice) -> bool:
    return await plan_chat.is_plans_on(_chat(context, user_id, voice))


async def reply_about_plan(
    context: ChatContext, user_id: str, message: IncomingMessage, voice: Voice
) -> list[str] | None:
    """ "paket", "sudah transfer", "perpanjang" or a plan question (D147), where it would
    have become a question for the model; None otherwise."""
    text, chat = message.text or "", _chat(context, user_id, voice)
    asked = read_plan_message(text)
    sign_up = _sign_up_asked(asked)
    if sign_up is not None:
        return await plan_sign_up.start(PlanTurn(context, chat, message, voice), sign_up.months)
    answered = await plan_chat.reply_to_words(chat, text)
    if answered is not None or asked is None:
        return answered
    reply = await answer_plan_message(chat, asked, _rules(voice))
    return None if reply is None else reply_texts(reply)


def _sign_up_asked(asked: PlanMessage | None) -> PlanQuestion | None:
    """Signing up or renewing asked alone, which starts the sign-up here (D148); None for any
    other message. A question with a case ("how early can I renew") is answered instead."""
    if asked is None or len(asked.questions) != 1:
        return None
    question = asked.questions[0]
    if question.topic not in SIGN_UP_TOPICS or question.details:
        return None
    return question


def _rules(voice: Voice) -> AnswerRules:
    words = ChatWords(
        voice.word(Word.WEB),
        voice.word(Word.REPORT),
        voice.word(Word.DELETE),
        voice.word(Word.UNDO),
    )
    return AnswerRules(plan_chat.next_step, "whatsapp", words)


async def reply_first(
    context: ChatContext,
    user_id: str,
    message: IncomingMessage,
    typed: Typed | None,
    voice: Voice,
) -> list[str] | None:
    """The answer to a code, to "is this the proof?" or to a sign-up's question (D148); None
    for any other message, which closes them, so a later "ya" saves a draft as usual. A
    photo leaves the proof's open: it may be the same album's (take_as_proof). A sticker,
    which gets no reply, leaves both."""
    if message.has_media:
        context.state.sign_ups.take(message)
        return None
    if message.text is None:
        return None
    turn = PlanTurn(context, _chat(context, user_id, voice), message, voice)
    sign_up_asked = context.state.sign_ups.take(message)
    proof_asked = context.state.proofs.take_question(user_id, context.state.clock())
    code = await plan_chat.reply_to_code(turn.chat, message.text)
    if code is not None:
        return code
    if sign_up_asked is not None:
        return await plan_sign_up.answer(turn, sign_up_asked, typed)
    return None if proof_asked is None else await _answer_proof(turn, proof_asked, typed)


async def _answer_proof(
    turn: PlanTurn, asked: ProofQuestion, typed: Typed | None
) -> list[str] | None:
    """ "ya" keeps the photos as the proof. "bukan" makes them what they would have been
    without the question; None for any other message."""
    context, user_id, voice = turn.context, turn.chat.user_id, turn.voice
    if typed is not None and typed.word is Word.YES:
        return await _keep_proofs(context, user_id, asked.messages, voice)
    if not is_no(turn.message.text or "", typed):
        return None
    return await drafts.photo_entry(context, user_id, asked.messages[0], voice)


async def take_as_proof(
    context: ChatContext, user_id: str, message: IncomingMessage, voice: Voice
) -> list[str] | None:
    """The reply to a photo kept as a proof or asked about; None leaves it as it is on any
    other day."""
    chat, proofs = _chat(context, user_id, voice), context.state.proofs
    if proofs.join_question(user_id, message):
        return []  # one question covers the album
    proofs.take_question(user_id, context.state.clock())  # a new photo closes an older one
    request = await plan_chat.open_request(chat)
    if request is None:
        return None
    is_same_album = proofs.is_same_album(user_id, message)
    reading = None if message.text is None else read_caption(message.text)
    if is_same_album or (reading == "only" and request["state"] != "approved"):
        return await _keep_proofs(context, user_id, (message,), voice, is_quiet=is_same_album)
    if reading == "only":  # paid, checked and approved: the code is what is left to do
        return await plan_chat.plan_status(chat)
    if reading == "none" or request["state"] not in ("waiting_payment", "rejected"):
        return None
    proofs.ask(user_id, message, context.state.clock())
    return [f"{chat.lines.proof_question}\n{chat.lines.proof_answer}"]


async def _keep_proofs(
    context: ChatContext,
    user_id: str,
    messages: tuple[IncomingMessage, ...],
    voice: Voice,
    is_quiet: bool = False,
) -> list[str]:
    """Sends each photo to Ava, then says so once; why, if one wasn't kept. `is_quiet`: a
    later photo of an album already answered for, so only a failure is said."""
    chat, said = _chat(context, user_id, voice), list[str]()
    for message in messages:
        is_kept, lines = await _keep_proof(context, chat, message)
        if is_kept:
            context.state.proofs.mark_kept(user_id, message)
        if not (is_kept and is_quiet):
            said.extend(line for line in lines if line not in said)
    return said


async def _keep_proof(
    context: ChatContext, chat: PlanChat, message: IncomingMessage
) -> tuple[bool, list[str]]:
    try:
        media = await context.gateway.download_media(message.chat_id, message.message_id)
    except (MediaUnavailableError, httpx.HTTPError) as error:
        log.warning("whatsapp_proof_failed error_type=%s", type(error).__name__)
        return False, [chat.lines.proof_failed.format(web=chat.web_word)]
    return await plan_chat.send_proof(chat, Upload(media.content, content_type=media.content_type))
