"""Puts the bot together, and the `ava-bot` command that runs it (long polling, D22).

Polling needs no public HTTPS address, so the bot runs on a laptop or behind
the VPS's firewall; a webhook can replace it at deployment (slice 7).

    ava-bot run    # needs TELEGRAM_BOT_TOKEN, AVA_CALLER_KEY and a running Ava (AVA_URL)
"""

import asyncio

import httpx
import typer
from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatType
from aiogram.fsm.storage.memory import MemoryStorage

from ava.telemetry import configure_tracing, inject_trace_context
from ava_client import AvaClient
from bot import assets, buttons, connect_chat, decisions, handlers, replies, sheet, signin
from bot.daily_summary import run_daily_summaries
from bot.holding_deletion import run_holding_reminders
from bot.newcomer_count import run_newcomer_count
from bot.people import BotContext
from bot.reply_limit import ReplyLimit
from bot.settings import BotSettings
from bot.sheet_notices import run_lost_sheet_notices
from bot.telemetry import SERVICE_NAME, instrument_dispatcher
from bot.typed_waits import end_waits_on_a_tap

ANSWER_TIMEOUT_SECONDS = 60.0  # a streamed answer stays open while Ava writes

app = typer.Typer(no_args_is_help=True, help="Ava's Telegram bot.")


@app.callback()
def main() -> None:
    """Without this, Typer makes a lone command the root, and `ava-bot run` fails."""


async def publish_commands(bot: Bot) -> None:
    """The list Telegram shows when someone types "/" in the chat, in each language (D41).

    The list without a language code is English, for every other Telegram language.
    """
    await bot.set_my_commands(replies.bot_commands(replies.LINES["en"]))
    for language in ("id", "ja"):
        commands = replies.bot_commands(replies.LINES[language])
        await bot.set_my_commands(commands, language_code=language)


def build_dispatcher(context: BotContext) -> Dispatcher:
    """Buttons first: a corrected amount must reach its handler before the plain-text one.

    Private chats only. Everything the bot says is one person's: a sign-in link, their
    money, their draft's buttons. In a group, `/web`'s one-time link would reach every
    member, and anyone could tap another member's ✅ or 🗑. Group messages and taps are
    left unanswered, before any router sees them.
    """
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.message.filter(F.chat.type == ChatType.PRIVATE)
    dispatcher.callback_query.filter(F.message.chat.type == ChatType.PRIVATE)
    dispatcher.include_routers(
        buttons.buttons_router(),
        signin.signin_router(),
        decisions.decisions_router(),
        connect_chat.connect_router(),
        assets.assets_router(),
        sheet.sheet_router(),  # its link wait before the plain-text handler
        handlers.messages_router(),
    )
    dispatcher["context"] = context
    end_waits_on_a_tap(dispatcher)
    instrument_dispatcher(dispatcher)
    return dispatcher


def _required(value: str | None, name: str) -> str:
    if not value:
        raise typer.BadParameter(f"{name} is not set: add it to .env")
    return value


def _newcomer_counts(
    bot: Bot, context: BotContext, settings: BotSettings
) -> asyncio.Task[None] | None:
    """The admin's daily count, when the bot knows the admin and holds the admin key."""
    if settings.admin_telegram_id is None or settings.admin_key is None:
        return None
    admin = (settings.admin_telegram_id, settings.admin_key)
    return asyncio.create_task(run_newcomer_count(bot, context.client, admin))


async def _run(settings: BotSettings) -> None:
    token = _required(settings.telegram_bot_token, "TELEGRAM_BOT_TOKEN")
    caller_key = _required(settings.caller_key, "AVA_CALLER_KEY")
    async with httpx.AsyncClient(
        base_url=settings.ava_url,
        timeout=ANSWER_TIMEOUT_SECONDS,
        event_hooks={"request": [inject_trace_context]},
    ) as http:
        context = BotContext(
            AvaClient(http, caller_key),
            settings.admin_telegram_id,
            admin_key=settings.admin_key,
            web_url=settings.web_url,
            assets_open=settings.assets_open,
        )
        bot = Bot(token)
        # At most 1 new message a second in one chat and 25 a second in total (D67).
        bot.session.middleware(
            ReplyLimit(settings.replies_per_second, settings.replies_per_chat_second)
        )
        summaries = asyncio.create_task(run_daily_summaries(bot, context.client))  # D42
        reminders = asyncio.create_task(run_holding_reminders(bot, context.client))  # D57
        lost_sheets = asyncio.create_task(run_lost_sheet_notices(bot, context.client))  # D62
        counts = _newcomer_counts(bot, context, settings)  # D78
        try:
            dispatcher = build_dispatcher(context)
            await publish_commands(bot)
            await dispatcher.start_polling(bot)  # pyright: ignore[reportUnknownMemberType] -- aiogram types its **kwargs loosely
        finally:
            summaries.cancel()
            reminders.cancel()
            lost_sheets.cancel()
            if counts is not None:
                counts.cancel()
            await bot.session.close()


@app.command()
def run() -> None:
    """Answer people on Telegram until stopped."""
    provider = configure_tracing(SERVICE_NAME)
    try:
        asyncio.run(_run(BotSettings()))
    finally:
        if provider is not None:
            provider.shutdown()
