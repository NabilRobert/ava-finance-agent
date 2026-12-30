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
from ava_client.payments import CountedOutcomeName, PlanPayments
from bot import plan_chat
from bot.plan_answer_values import ChatWords
from bot.plan_answers import AnswerRules, answer_plan_message, texts_for
from bot.plan_chat import PlanChat
from bot.plan_follow_ups import (
    PlanCount,
    answer_after_plan,
    counts_of,
    read_after_plan,
    remember_plan_reply,
    send_counts,
)
from bot.plan_memory import LastPlanAnswer
from bot.plan_menu import reply_texts
from whatsapp import drafts, plan_sign_up
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import IncomingMessage, MediaUnavailableError
from whatsapp.name_wait import is_name_asked
from whatsapp.paid_state import WHERE_IT_STANDS, says_it_is_paid, where_the_payment_stands
from whatsapp.plan_sign_up_lines import PLAN_SIGN_UP_LINES, sign_up_here
from whatsapp.plan_state import ProofQuestion
from whatsapp.plan_turn import PlanTurn
from whatsapp.words import Typed, Word, is_no

log = logging.getLogger(__name__)
# Answered by signing up here in the chat (D148); any other topic in bot/plan_chat.py.
SIGN_UP_TOPICS: Final = (PlanTopic.SIGN_UP, PlanTopic.RENEW)


def _chat(context: ChatContext, user_id: str, voice: Voice) -> PlanChat:
    here = sign_up_here(voice.language)
    web = voice.word(Word.WEB)
    email = context.support_email
    return PlanChat(context.client, user_id, voice.language, web, here, email)


async def is_plans_on(context: ChatContext, user_id: str, voice: Voice) -> bool:
    return await plan_chat.is_plans_on(_chat(context, user_id, voice))


async def reply_about_plan(
    context: ChatContext, user_id: str, message: IncomingMessage, voice: Voice
) -> list[str] | None:
    """ "paket", "sudah bayar" (D160), "perpanjang" or a plan question (D147), where it would
    have become a question for the model; None otherwise."""
    text, chat = message.text or "", _chat(context, user_id, voice)
    if says_it_is_paid(text):
        stands = await where_the_payment_stands(chat, _rules(voice))
        if stands is not None:
            _note_answered(context, user_id, WHERE_IT_STANDS)
        return stands
    asked = read_plan_message(text)
    sign_up = _sign_up_asked(asked)
    if sign_up is not None:
        return await plan_sign_up.start(PlanTurn(context, chat, message, voice), sign_up.months)
    answered = await plan_chat.reply_to_words(chat, text)
    if answered is not None or asked is None:
        return answered
    reply = await answer_plan_message(chat, asked, _rules(voice))
    if reply is None:
        return None
    _note_answered(context, user_id, asked)
    return reply_texts(reply)


def _note_answered(context: ChatContext, user_id: str, asked: PlanMessage) -> None:
    """For the next message ("makasih", "terus gimana?") and for the plan counts (D147)."""
    remember_plan_reply(context.state.plan_answers, user_id, asked, context.state.clock())
    context.state.plan_counts.extend(counts_of(asked, "answered"))


async def send_plan_counts(context: ChatContext) -> None:
    """The plan counts this reply held, once it is sent (D147), so a slow Ava never delays
    it. Taken before the first await: another chat's reply may send its own meanwhile."""
    counts = list(context.state.plan_counts)
    context.state.plan_counts.clear()
    await send_counts(PlanPayments(context.client), counts)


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
    """The answer to a code, to "is this the proof?", to a sign-up's question (D148), or to
    the last plan answer (a pick, a follow-up or thanks, D147); None for any other message,
    which closes them, so a later "ya" saves a draft as usual. A photo leaves the proof's
    open: it may be the same album's (take_as_proof). A sticker, which gets no reply, leaves
    the proof's and the sign-up's. Every message ends the last plan answer's turn."""
    last_plan = context.state.plan_answers.take(user_id, context.state.clock())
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
    if proof_asked is not None:
        return await _answer_proof(turn, proof_asked, typed)
    return await _reply_after_plan(turn, last_plan)


def _is_waiting(context: ChatContext, user_id: str) -> bool:
    """A draft, or a bare amount's name: a follow-up never answers in their place (R22)."""
    return context.state.newest_draft(user_id) is not None or is_name_asked(context, user_id)


async def _reply_after_plan(turn: PlanTurn, last: LastPlanAnswer | None) -> list[str] | None:
    """A pick from the menu, a follow-up or thanks (D147); a sign-up picked or followed up
    starts here, as one asked for (D148). None for any other message, with no plan answer
    just before (`last` None) or with something else waiting."""
    if last is None or _is_waiting(turn.context, turn.chat.user_id):
        return None
    menu = texts_for(turn.voice.language).menu
    after = read_after_plan(last, turn.message.text or "", menu)
    if after is None:
        return None
    sign_up = None if after.question is None else _sign_up_asked(PlanMessage((after.question,)))
    state = turn.context.state
    if sign_up is not None:
        outcome: CountedOutcomeName = "picked" if after.is_picked else "answered"
        state.plan_counts.append(PlanCount(sign_up.topic.value, outcome))
        return await plan_sign_up.start(turn, sign_up.months)
    memory, now = state.plan_answers, state.clock()
    answered = await answer_after_plan(turn.chat, after, _rules(turn.voice), memory, now)
    if answered is None:
        return None
    state.plan_counts.extend(answered.counts)
    return reply_texts(answered.reply)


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
    chat, said, is_any_kept = _chat(context, user_id, voice), list[str](), False
    for message in messages:
        is_kept, lines = await _keep_proof(context, chat, message)
        if is_kept:
            is_any_kept = True
            context.state.proofs.mark_kept(user_id, message)
        if not (is_kept and is_quiet):
            said.extend(line for line in lines if line not in said)
    if is_any_kept and not is_quiet and await _hears_only_here(chat):
        said.append(PLAN_SIGN_UP_LINES[voice.language].ask_when_paid)
    return said


async def _hears_only_here(chat: PlanChat) -> bool:
    """No Telegram, so nothing tells them of the approval until they write (D160). Ava not
    answering only leaves the line out: the proof is kept."""
    try:
        mine = await chat.payments.mine(chat.user_id)
    except httpx.HTTPError:
        return False
    return mine is not None and not mine["has_telegram"]


async def _keep_proof(
    context: ChatContext, chat: PlanChat, message: IncomingMessage
) -> tuple[bool, list[str]]:
    try:
        media = await context.gateway.download_media(message.chat_id, message.message_id)
    except (MediaUnavailableError, httpx.HTTPError) as error:
        log.warning("whatsapp_proof_failed error_type=%s", type(error).__name__)
        return False, [chat.lines.proof_failed.format(web=chat.web_word)]
    return await plan_chat.send_proof(chat, Upload(media.content, content_type=media.content_type))
