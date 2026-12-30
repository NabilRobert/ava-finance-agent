"""What the bot does with each message and button (D20, D21, D23, D35).

Every message first asks Ava who the person is: someone who hasn't accepted
the agreement sees it first (D35), and only accepting registers a newcomer, who
is let in at once (open sign-up, D78); the admin, and only the admin, is told
(bot/decisions.py). An approved person's message is read into a draft entry;
if it isn't an entry, it is asked as a question and the answer streams into
one message. A photo with a caption drafts its entry and is attached when the
person saves it; one captioned with only an amount waits for its name with it
(bot/name_wait_photos.py). Nothing is saved without a ✅.

The chat is the person's Ask thread, the same one the web shows (D37): every message
reaches Ava with the `telegram` channel, so Ava remembers the thread and keeps each
exchange, and `/new` starts her memory afresh.
"""

import html
import math
import re
from typing import Literal

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, LinkPreviewOptions, Message

from ava.ask.complaints import asks_to_open_the_web
from ava.ask.kind_line import kind_line_for
from ava.parsing.typed_words import is_assets_word, is_help_word
from ava.people.businesses import INVITE_TOKEN_BYTES
from ava_client.whatsapp import WhatsAppConnectionJson
from bot import layout, replies
from bot.agreement import AgreementPrompt, show_agreement
from bot.answers import CHANNEL, send_kind_line, stream_answer
from bot.approval import approved_router
from bot.assets import offer_holding
from bot.assets_switch import on_aset
from bot.cell import sendable
from bot.command_typos import ask_about_typo
from bot.commands import TelegramCommand
from bot.connect_chat import CONNECT_PREFIX, ask_to_connect
from bot.daily_summary import on_summary
from bot.decisions import ask_to_join
from bot.frozen import is_unpaid, on_telegram, read_frozen, read_frozen_response
from bot.holding_deletion import undo_holdings_deletion
from bot.language import language_of
from bot.lines import Lines
from bot.name_wait_photos import settle_waiting_photo
from bot.people import DECLINED, BotContext, approved_user, known_user
from bot.plan_messages import (
    end_plan_turn,
    is_about_a_payment,
    plan_help,
    reply_about_plan,
    reply_after_plan,
)
from bot.report_lines import question_too_long, report_lines_for
from bot.reports import IDLE_OR_REPORT_WAITING
from bot.support_lines import help_line
from bot.typed_waits import end_typed_wait
from bot.whatsapp_connect import connect_button, read_connection, whatsapp_too

INVITE_PREFIX = "join_"  # an invite link is t.me/<bot>?start=join_<token> (D23)
# A token as Yosan makes them (secrets.token_urlsafe): at most 32 URL-safe characters. Any
# other code is refused before it rides on the agreement's button, whose data Telegram caps
# at 64 bytes and aiogram splits on ":".
MAX_INVITE_CHARS = math.ceil(INVITE_TOKEN_BYTES * 4 / 3)
INVITE_TOKEN = re.compile(rf"[A-Za-z0-9_-]{{1,{MAX_INVITE_CHARS}}}")


async def _join(message: Message, bot: Bot, context: BotContext, token: str) -> None:
    """Someone opened an invite link: they accept the agreement first if they owe it (D35)."""
    who = message.from_user
    assert who is not None  # checked by on_start
    if INVITE_TOKEN.fullmatch(token) is None:
        await message.answer(replies.lines_for(who).invite_invalid)
        return
    person = await context.client.person(who.id, who.full_name, who.username)
    if person.status == DECLINED:
        return  # blocked, or on the blocked list (D91): silent, as everywhere
    if person.needs_agreement:
        prompt = AgreementPrompt(token, person.user_id is not None, context.is_offer_told)
        await show_agreement(message, who, context.client, context.web_url, prompt)
        return
    await message.answer(await ask_to_join(bot, context, who, person, token))


async def on_start(message: Message, bot: Bot, context: BotContext, command: CommandObject) -> None:
    if message.from_user is None:
        return
    if command.args and command.args.startswith(INVITE_PREFIX):
        await _join(message, bot, context, command.args.removeprefix(INVITE_PREFIX))
        return
    if command.args and command.args.startswith(CONNECT_PREFIX):
        await ask_to_connect(message, context, command.args.removeprefix(CONNECT_PREFIX))
        return
    if await approved_user(message.from_user, message, context) is not None:
        await message.answer(**sendable(layout.welcome(replies.lines_for(message.from_user))))


def _is_help_word(text: str | None) -> bool:
    """The help word typed alone, read as WhatsApp reads it (ava/parsing/typed_words.py):
    Yosan's fixed replies to a greeting or thanks point to it (D112, ava/ask/prompts.py).
    `text` is None for a message with no text, such as a photo with no caption."""
    return text is not None and is_help_word(text)


def _bold(text: str) -> str:
    return f"<b>{text}</b>"


async def _reply_to_name_wait(message: Message, status: object, lines: Lines) -> bool:
    """D112: a bare amount is asked its name, and "batal" ends that wait. True if replied."""
    if status == "needs_name":
        typed = message.text if message.text is not None else message.caption  # a photo's
        question = replies.name_question(typed or "", lines, _bold, html.escape)
        await message.answer(question, parse_mode="HTML")
        return True
    if status == "name_cancelled":
        await message.answer(lines.name_wait_cancelled)
        return True
    return False


async def _reply_to_draft(message: Message, draft: dict[str, object]) -> bool:
    """Shows a draft with its buttons, or says why there is none. True if a draft was shown."""
    lines = replies.lines_for(message.from_user)
    status = draft.get("status")
    frozen = read_frozen(draft)
    if frozen is not None:
        await message.answer(frozen.line(on_telegram(message.from_user)))
        return False
    if await _reply_to_name_wait(message, status, lines):
        return False
    if status in ("draft", "choose_amount"):
        buttons = replies.draft_buttons(draft, lines)
        await message.answer(reply_markup=buttons, **sendable(layout.draft_card(draft, lines)))
        return True
    if status == "sensitive_number":
        await message.answer(lines.sensitive)
    elif status == "unreadable":
        await message.answer(replies.unreadable_line(str(draft.get("why")), lines))
    elif draft.get("reason") == "awaiting_approval":
        await message.answer(lines.still_waiting)
    elif draft.get("reason") == "rate_limited":
        await message.answer(lines.slow_down)
    return False


async def _ask(message: Message, context: BotContext, user_id: str, question: str) -> None:
    """The answer, or the "too long" line WhatsApp says too for a question Ask would refuse."""
    too_long = question_too_long(question, report_lines_for(message.from_user))
    if too_long is not None:
        await message.answer(too_long)
        return
    await stream_answer(message, context.client, user_id, question)


# What the person's text may be answering: nothing, a question of Yosan's (the default for
# a text passed on from elsewhere), or a report waiting for Send.
Waiting = Literal["nothing", "answer", "report"]


async def entry_from_text(
    message: Message, context: BotContext, user_id: str, text: str, waiting: Waiting = "answer"
) -> None:
    """The text as an entry's draft, or as a question when it isn't one. Only when nothing
    waits may "lapot" be asked about (D158). While a report waits for Send, a complaint is
    pointed to it: /lapor would drop it (bug 257)."""
    draft = await context.client.draft(user_id, text, CHANNEL)
    settle_waiting_photo(context, user_id, draft, None)
    # Frozen for not paying, their plan is still answered for: how else would they pay (D160)?
    may_be_about_plan = draft.get("status") == "not_an_entry" or is_unpaid(draft)
    # A complaint that asks how to reach the web may get the plan's line (bug 258).
    is_complaint = draft.get("is_complaint") is True and not asks_to_open_the_web(text)
    # Never a plan's: the kind line's message (D156) and a complaint (D158). Ask answers both.
    is_asks = is_complaint or kind_line_for(text) is not None
    if (
        may_be_about_plan
        and not is_asks
        and await reply_about_plan(message, context, user_id, text)
    ):
        return
    if draft.get("status") == "not_an_entry":
        # Any complaint still here would get Ask's line, which points to /lapor (bug 257).
        if draft.get("is_complaint") is True and waiting == "report":
            await message.answer(report_lines_for(message.from_user).still_waiting)
            return
        if waiting != "nothing" or not await ask_about_typo(message, context, text):
            await _ask(message, context, user_id, text)
        return
    await send_kind_line(message, text)  # first; the draft's message never reaches Ask (D156)
    await _reply_to_draft(message, draft)


async def on_text(message: Message, context: BotContext, user_id: str, state: FSMContext) -> None:
    if message.text is None:
        return
    if await reply_after_plan(message, context, user_id):  # a menu's "2" is no amount (D147)
        return
    if context.assets_open and is_assets_word(message.text):  # "aset" alone is /aset (D119)
        await on_aset(message, context, user_id)
        return
    # With assets on, "emas 10 gram" is a holding (D55); anything else goes on as before.
    if await offer_holding(message, context, user_id, message.text):
        return
    # Here a state is only Reporting.confirm (IDLE_OR_REPORT_WAITING): a report waits for Send.
    waiting: Waiting = "nothing" if await state.get_state() is None else "report"
    await entry_from_text(message, context, user_id, message.text, waiting)


async def on_photo(message: Message, context: BotContext, user_id: str, state: FSMContext) -> None:
    if not message.photo:
        return
    file_id = message.photo[-1].file_id  # the largest size
    end_plan_turn(context, user_id)
    if await is_about_a_payment(message, context, user_id):  # not paid for here (D140)
        return
    if not message.caption:
        await message.answer(replies.lines_for(message.from_user).photo_needs_caption)
        return
    # A new entry: the person moved on from a draft's wait, so the next message isn't its
    # answer (a tap ends a wait the same way, bot/typed_waits.py).
    await end_typed_wait(state)
    if await offer_holding(message, context, user_id, message.caption):
        return  # read as the same text is, so "tabungan bca 15jt" never becomes spending
    await send_kind_line(message, message.caption)  # before the draft or its note (D156)
    await entry_from_photo(message, context, user_id, message.caption, file_id)


async def entry_from_photo(
    message: Message, context: BotContext, user_id: str, caption: str, file_id: str
) -> None:
    """The caption's draft, with the photo kept until it is saved."""
    draft = await context.client.draft(user_id, caption, CHANNEL)
    if draft.get("status") == "not_an_entry":  # "save" alone: say which entry, never silence
        await message.answer(replies.lines_for(message.from_user).photo_needs_caption)
        return
    settle_waiting_photo(context, user_id, draft, file_id)  # only an amount: it waits
    if await _reply_to_draft(message, draft):
        context.photos[str(draft["draft_id"])] = file_id


async def on_delete(message: Message, context: BotContext) -> None:
    """Works without the newest agreement: deleting is how consent is withdrawn (D35)."""
    if message.from_user is None:
        return
    user_id = await known_user(message.from_user, context)
    if user_id is not None:
        lines = replies.lines_for(message.from_user)
        keeps_payments = await context.client.keeps_payment_records(user_id)
        question = layout.delete_question(lines, keeps_payments=keeps_payments)
        await message.answer(reply_markup=replies.delete_buttons(lines), **sendable(question))
        return
    await approved_user(message.from_user, message, context)  # says why not


async def on_help(message: Message, context: BotContext, user_id: str) -> None:
    """`/help`: what the bot does and its commands, for people already let in, and that Yosan
    is on WhatsApp too while it has a number."""
    lines = replies.lines_for(message.from_user)
    whatsapp = whatsapp_too(await read_connection(context, user_id), lines, "help")
    plan = await plan_help(message, context, user_id)
    support = help_line(language_of(message.from_user), context.support_email)
    # No preview card for the wa.me link: the help is a list, not an invitation.
    await message.answer(
        **sendable(layout.help_message(lines, plan, whatsapp, support)),
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def on_new_topic(message: Message, context: BotContext, user_id: str) -> None:
    """`/new`: Ava answers from here without the earlier questions (D37); a frozen account
    hears the frozen line (D102, D160), any other failure nothing, as before."""
    response = await context.client.new_topic(user_id, CHANNEL)
    frozen = read_frozen_response(response)
    if response.is_success:
        await message.answer(replies.lines_for(message.from_user).new_topic)
    elif frozen is not None:
        await message.answer(frozen.line(on_telegram(message.from_user)))


def _web_buttons(
    code: str, connection: WhatsAppConnectionJson | None, lines: Lines
) -> InlineKeyboardMarkup:
    """Copy code, and under it Connect WhatsApp when there is one to offer."""
    rows = replies.copy_code_button(code, lines).inline_keyboard
    whatsapp = connect_button(connection, lines)
    if whatsapp is not None:
        rows = [*rows, *whatsapp.inline_keyboard]
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def on_web(message: Message, context: BotContext, user_id: str) -> None:
    """A one-time link and code that sign this person in on the web app (D30, 2.2), and,
    while Yosan has a WhatsApp number, its chat link, with a button to connect it until
    connected (D71).

    Protected: Telegram won't let it be forwarded, saved or copied as a message, so it
    stays in this chat. Another device sends /web from there."""
    link = await context.client.signin_link(user_id)
    lines = replies.lines_for(message.from_user)
    connection = await read_connection(context, user_id)
    text = replies.signin_link(context.web_url, link, lines)
    whatsapp = whatsapp_too(connection, lines, "web")
    await message.answer(
        text if whatsapp is None else f"{text}\n\n{whatsapp}",
        parse_mode=None,
        reply_markup=_web_buttons(link.code, connection, lines),
        protect_content=True,
        # Telegram would open the link to draw a preview; the page needs the code anyway.
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def on_undo(message: Message, context: BotContext) -> None:
    if message.from_user is None:
        return
    who = message.from_user
    person = await context.client.person(who.id, who.full_name, who.username)
    lines = replies.lines_for(who)
    if person.user_id is None:
        await message.answer(lines.nothing_to_undo)
    elif await context.client.undo_delete(person.user_id):
        await message.answer(lines.undone)
    else:
        await undo_holdings_deletion(message, who, context, person.user_id)


def messages_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    router = Router()
    # For anyone: an invite, deleting (how consent is withdrawn, D35) and undoing it.
    router.message(CommandStart())(on_start)
    router.message(Command("delete"))(on_delete)
    router.message(Command("undo"))(on_undo)
    # The rest only for approved people (bot/approval.py), who arrive with their user_id.
    approved = approved_router("approved messages")
    approved.message(Command(TelegramCommand.HELP))(on_help)
    approved.message(Command(TelegramCommand.WEB))(on_web)
    approved.message(Command("new"))(on_new_topic)
    approved.message(Command(TelegramCommand.SUMMARY))(on_summary)
    # Typed text is answered while a report waits for Send, which keeps waiting (bug 135).
    idle = IDLE_OR_REPORT_WAITING
    approved.message(F.text.func(_is_help_word), idle)(on_help)
    # Not an unknown command: "/foo" gets no reply, as before, not a check of who sent it.
    approved.message(F.text, ~F.text.startswith("/"), idle)(on_text)
    approved.message(F.photo)(on_photo)
    router.include_router(approved)
    return router
