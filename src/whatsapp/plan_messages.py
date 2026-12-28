"""A plan in the WhatsApp chat (D132 to D134): the code, "paket", and the photo of a proof.

bot/plan_chat.py decides and words the answers, for both chats. This is WhatsApp's side:
typed words where Telegram has buttons, and photos fetched from WAHA only once they are
known to be a proof. The rules are Telegram's (bot/plan_messages.py).
"""

import logging
from typing import Final

import httpx

from ava.parsing.payment_words import read_payment_text
from ava.parsing.typed_words import normal_word
from ava_client import Upload
from bot import plan_chat
from bot.plan_chat import PlanChat
from whatsapp import drafts
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import IncomingMessage, MediaUnavailableError
from whatsapp.words import Typed, Word

log = logging.getLogger(__name__)
# The answers that mean "not the proof", beside "batal" (words.py).
NO_WORDS: Final = frozenset(
    {"bukan", "tidak", "nggak", "gak", "enggak", "no", "nope", "いいえ", "違います"}
)


def _chat(context: ChatContext, user_id: str, voice: Voice) -> PlanChat:
    return PlanChat(context.client, user_id, voice.language, voice.word(Word.WEB))


async def is_plans_on(context: ChatContext, user_id: str, voice: Voice) -> bool:
    return await plan_chat.is_plans_on(_chat(context, user_id, voice))


async def reply_about_plan(
    context: ChatContext, user_id: str, text: str, voice: Voice
) -> list[str] | None:
    """ "paket" or "sudah transfer", where it would have become a question; None otherwise."""
    return await plan_chat.reply_to_words(_chat(context, user_id, voice), text)


async def reply_first(
    context: ChatContext,
    user_id: str,
    message: IncomingMessage,
    typed: Typed | None,
    voice: Voice,
) -> list[str] | None:
    """The answer to a code, or to "is this the proof?"; None for any other message, which
    closes that question, so a later "ya" saves a draft as usual. A photo leaves it open:
    it may be the same album's (take_as_proof)."""
    if message.has_media or message.text is None:
        return None
    asked = context.state.proofs.take_question(user_id, context.state.clock())
    code = await plan_chat.reply_to_code(_chat(context, user_id, voice), message.text)
    if code is not None or asked is None:
        return code
    if typed is not None and typed.word is Word.YES:
        return await _keep_proofs(context, user_id, asked.messages, voice)
    is_no = typed is not None and typed.word is Word.CANCEL
    if not is_no and normal_word(message.text) not in NO_WORDS:
        return None
    # Not a proof: what the photo would have been without the question.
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
    reading = None if message.text is None else read_payment_text(message.text)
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
