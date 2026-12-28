"""A plan in the Telegram chat (D132 to D134): the code, "paket", and the photo of a proof.

plan_chat.py decides and words the answers, for both chats. This is Telegram's side:

- `on_code` runs before every other handler, so "PAKET 48213" is never taken as the name or
  the amount the bot was waiting for. When it isn't a code after all, the message goes on
  to the handler it would have reached.
- `take_as_proof` runs first on every photo, and lets it pass unless a request is open. A
  caption of payment words alone is the proof; no caption, or more than payment words, asks
  with two buttons; any other caption is a receipt, as always.
- A file (the bank's PDF, or a picture sent as a file) is read the same way, but only while
  a request is open. Otherwise the bot is silent about files, as before.
"""

from typing import Final

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramAPIError
from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    User,
)

from ava.parsing.payment_words import read_payment_text
from ava.parsing.plan_words import may_hold_a_code
from ava_client import Upload
from bot import plan_chat, replies
from bot.approval import Tapped, approved_router
from bot.language import language_of
from bot.people import BotContext, known_user
from bot.plan_chat import PlanChat
from bot.proof_memory import ProofQuestion

WEB_COMMAND: Final = "/web"
PROOF_TYPES: Final = frozenset({"application/pdf", "image/jpeg", "image/png", "image/webp"})
MAX_FILE_BYTES: Final = 10 * 1024 * 1024  # Ava's limit (entries/files.py)


class AnswerProof(CallbackData, prefix="proof"):
    """Under "is this the proof?": yes or no, for the photos kept under the token."""

    token: str
    is_proof: bool


def _chat(context: BotContext, user_id: str, who: User | None) -> PlanChat:
    return PlanChat(context.client, user_id, language_of(who), WEB_COMMAND)


async def _say(message: Message, texts: list[str]) -> None:
    for text in texts:
        await message.answer(text, parse_mode=None)


async def on_code(message: Message, context: BotContext, user_id: str) -> None:
    chat = _chat(context, user_id, message.from_user)
    answered = await plan_chat.reply_to_code(chat, message.text or "")
    if answered is None:
        raise SkipHandler  # an amount, or plans are off: the next handler reads it
    await _say(message, answered)


async def reply_about_plan(message: Message, context: BotContext, user_id: str, text: str) -> bool:
    """ "paket" or "sudah transfer", where it would have become a question. True if answered."""
    answered = await plan_chat.reply_to_words(_chat(context, user_id, message.from_user), text)
    if answered is None:
        return False
    await _say(message, answered)
    return True


async def plan_help(message: Message, context: BotContext, user_id: str) -> str | None:
    """/help's line about "paket"; None while plans are off."""
    chat = _chat(context, user_id, message.from_user)
    return chat.lines.help if await plan_chat.is_plans_on(chat) else None


async def take_as_proof(message: Message, context: BotContext, user_id: str, file_id: str) -> bool:
    """True when the photo was kept as a proof, or asked about; False leaves it as it is on
    any other day."""
    album, caption = message.media_group_id, message.caption
    reading = None if caption is None else read_payment_text(caption)
    if album is not None and reading == "only":
        context.proofs.mark_album(album)  # before any wait: its other photos come right after
    chat = _chat(context, user_id, message.from_user)
    request = await plan_chat.open_request(chat)
    if request is None:
        return False
    is_in_proof_album = caption is None and context.proofs.is_proof_album(album)
    if reading == "only" and request["state"] == "approved":
        await _say(message, await plan_chat.plan_status(chat) or [])
        return True
    if reading == "only" or is_in_proof_album:
        files = (file_id, *context.proofs.take_album(album))
        await _keep_proofs(message, chat, files, is_quiet=is_in_proof_album)
        return True
    if reading == "none" or request["state"] not in ("waiting_payment", "rejected"):
        return False
    await _ask(message, context, chat, ProofQuestion(user_id, (file_id,), caption, album))
    return True


async def _ask(
    message: Message, context: BotContext, chat: PlanChat, question: ProofQuestion
) -> None:
    token = context.proofs.ask(question)
    if token is None:
        return  # another photo of the album just asked about: one question covers both
    row = [
        InlineKeyboardButton(
            text=words, callback_data=AnswerProof(token=token, is_proof=is_proof).pack()
        )
        for words, is_proof in ((chat.lines.proof_yes, True), (chat.lines.proof_no, False))
    ]
    buttons = InlineKeyboardMarkup(inline_keyboard=[row])
    await message.answer(chat.lines.proof_question, reply_markup=buttons, parse_mode=None)


async def _keep_proofs(
    message: Message, chat: PlanChat, file_ids: tuple[str, ...], is_quiet: bool
) -> None:
    """Sends each file to Ava, then says so once; why, if one wasn't kept. `is_quiet`: a
    later photo of an album already answered for, so only a failure is said."""
    said: list[str] = []
    for file_id in file_ids:
        is_kept, lines = await _keep_proof(message.bot, chat, file_id)
        if is_kept and is_quiet:
            continue
        said.extend(line for line in lines if line not in said)
    await _say(message, said)


async def _keep_proof(bot: Bot | None, chat: PlanChat, file_id: str) -> tuple[bool, list[str]]:
    failed = [chat.lines.proof_failed.format(web=chat.web_word)]
    if bot is None:  # aiogram's type for a message bound to no bot; ours always are
        return False, failed
    try:
        downloaded = await bot.download(file_id)
    except TelegramAPIError:
        return False, failed
    if downloaded is None:
        return False, failed
    return await plan_chat.send_proof(chat, Upload(downloaded.read()))


async def on_proof_answer(
    callback: CallbackQuery, context: BotContext, callback_data: AnswerProof, tapped: Tapped
) -> None:
    from bot.handlers import entry_from_photo  # here, not at the top: handlers imports this module

    chat = _chat(context, tapped.user_id, callback.from_user)
    question = context.proofs.take(callback_data.token, tapped.user_id)
    await callback.answer()
    if question is None:
        await tapped.shown.edit_text(chat.lines.question_gone, parse_mode=None)
        return
    await tapped.shown.delete()
    # The question is the bot's own message; the replies need the person who tapped.
    asked = tapped.shown.model_copy(update={"from_user": callback.from_user})
    if callback_data.is_proof:
        await _keep_proofs(asked, chat, question.file_ids, is_quiet=False)
    elif question.caption is None:
        await asked.answer(replies.lines_for(callback.from_user).photo_needs_caption)
    else:
        file_id = question.file_ids[0]
        await entry_from_photo(asked, context, tapped.user_id, question.caption, file_id)


async def on_file(message: Message, context: BotContext) -> None:
    """A PDF or a picture sent as a file. Outside the approved handlers, which would show
    the agreement to someone who only sent a file and was never answered before."""
    file, who = message.document, message.from_user
    if file is None or who is None or file.mime_type not in PROOF_TYPES:
        return
    user_id = await known_user(who, context)
    if user_id is None:
        return
    if (file.file_size or 0) > MAX_FILE_BYTES:
        chat = _chat(context, user_id, who)
        if await plan_chat.open_request(chat) is not None:
            await _say(message, [chat.lines.proof_too_large])
        return
    await take_as_proof(message, context, user_id, file.file_id)


def plan_router() -> Router:
    router = Router(name="plan")
    router.message(F.document)(on_file)
    approved = approved_router("approved plan messages")
    approved.message(F.text.func(may_hold_a_code))(on_code)
    approved.callback_query(AnswerProof.filter())(on_proof_answer)
    router.include_router(approved)
    return router
