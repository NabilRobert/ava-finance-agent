"""Puts the bot together, and the `ava-bot` command that runs it (long polling, D22).

Polling needs no public HTTPS address, so the bot runs on a laptop or behind
the VPS's firewall; a webhook can replace it at deployment (slice 7).

    ava-bot run    # needs TELEGRAM_BOT_TOKEN, AVA_CALLER_KEY and a running Ava (AVA_URL)
    ava-bot tell-terms [--dry-run]    # once after a deploy: the terms notice (D106)
"""

import asyncio
from typing import Annotated

import httpx
import typer
from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatType
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from ava.telemetry import configure_tracing, inject_trace_context
from ava_client import AvaClient
from ava_client.terms_notice import AnotherRunInProgress
from bot import assets, buttons, connect_chat, decisions, handlers, replies, sheet, signin
from bot.announcements import run_announcements
from bot.command_typos import command_typos_router
from bot.daily_summary import run_daily_summaries
from bot.ending_reminders import run_ending_reminders
from bot.holding_deletion import run_holding_reminders
from bot.kind_line_first import kind_line_router
from bot.language import Language, ask_ava_for_languages, offered
from bot.newcomer_count import run_newcomer_count
from bot.people import BotContext
from bot.plan_messages import plan_router
from bot.reply_limit import ReplyLimit
from bot.report_lines import REPORT_LINES
from bot.reports import COMMAND, reports_router
from bot.settings import BotSettings
from bot.sheet_notices import run_lost_sheet_notices
from bot.telemetry import SERVICE_NAME, instrument_dispatcher
from bot.tell_terms import owed_counts, report_lines, tell_terms
from bot.told_days import TellSentDays, watch_updates
from bot.typed_waits import end_waits_on_a_tap
from bot.username_notices import run_username_notices
from bot.usernames import usernames_router

OTHER_LANGUAGES: tuple[Language, ...] = ("id", "ja")  # English is the list without a code
ANSWER_TIMEOUT_SECONDS = 60.0  # a streamed answer stays open while Ava writes

app = typer.Typer(no_args_is_help=True, help="Ava's Telegram bot.")


@app.callback()
def main() -> None:
    """Without this, Typer makes a lone command the root, and `ava-bot run` fails."""


def _commands(language: Language, is_reports_on: bool) -> list[BotCommand]:
    """The language's commands, with /lapor only while reports are on (D98)."""
    commands = replies.bot_commands(replies.LINES[language])
    if is_reports_on:
        commands.append(BotCommand(command=COMMAND, description=REPORT_LINES[language].command))
    return commands


async def publish_commands(bot: Bot, is_reports_on: bool = False) -> None:
    """The list Telegram shows when someone types "/" in the chat, in each language (D41).

    The list without a language code is English, for every other Telegram language.
    """
    await bot.set_my_commands(_commands("en", is_reports_on))
    for language in OTHER_LANGUAGES:
        if language not in offered():  # Japanese is switched off (D154)
            continue
        await bot.set_my_commands(_commands(language, is_reports_on), language_code=language)


def build_dispatcher(context: BotContext, is_reports_on: bool = False) -> Dispatcher:
    """Buttons first: a corrected amount must reach its handler before the plain-text one.

    Private chats only. Everything the bot says is one person's: a sign-in link, their
    money, their draft's buttons. In a group, `/web`'s one-time link would reach every
    member, and anyone could tap another member's ✅ or 🗑. Group messages and taps are
    left unanswered, before any router sees them.
    """
    dispatcher = Dispatcher(storage=MemoryStorage())
    watch_updates(dispatcher)  # a deletion day named in a reply counts once it went (D160)
    dispatcher.message.filter(F.chat.type == ChatType.PRIVATE)
    dispatcher.callback_query.filter(F.message.chat.type == ChatType.PRIVATE)
    dispatcher.include_routers(
        kind_line_router(),  # the kind line before any other step takes the message (D156)
        plan_router(),  # a plan's code (D134) before a wait for a name or an amount takes it
        usernames_router(),  # "username citra" (D144), before those waits too
        buttons.buttons_router(),
        signin.signin_router(),
        decisions.decisions_router(),
        connect_chat.connect_router(),
        assets.assets_router(),
        sheet.sheet_router(),  # its link wait before the plain-text handler
    )
    if is_reports_on:  # D98: /lapor and its text wait, before the plain-text handler
        dispatcher.include_router(reports_router())
    dispatcher.include_router(handlers.messages_router())
    dispatcher.include_router(command_typos_router())  # "/lapot", after every real command (D158)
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
            AvaClient(http, caller_key, "telegram"),
            settings.admin_telegram_id,
            admin_key=settings.admin_key,
            web_url=settings.web_url,
            assets_open=settings.assets_open,
            reports_on=settings.reports_on,
            support_email=settings.support_email,
            is_offer_told=settings.plans_start_on is not None,
        )
        bot = Bot(token)
        # At most 1 new message a second in one chat and 25 a second in total (D67).
        bot.session.middleware(
            ReplyLimit(settings.replies_per_second, settings.replies_per_chat_second)
        )
        bot.session.middleware(TellSentDays(context.client))
        summaries = asyncio.create_task(run_daily_summaries(bot, context.client))  # D42
        reminders = asyncio.create_task(run_holding_reminders(bot, context.client))  # D57
        lost_sheets = asyncio.create_task(run_lost_sheet_notices(bot, context.client))  # D62
        endings = asyncio.create_task(run_ending_reminders(bot, context.client))  # D138
        announcements = asyncio.create_task(run_announcements(bot, context.client))  # D142
        usernames = asyncio.create_task(run_username_notices(bot, context.client))  # D144
        counts = _newcomer_counts(bot, context, settings)  # D78
        try:
            await ask_ava_for_languages(context.client)  # D154, before the menus
            dispatcher = build_dispatcher(context, settings.reports_on)
            await publish_commands(bot, settings.reports_on)
            await dispatcher.start_polling(bot)  # pyright: ignore[reportUnknownMemberType] -- aiogram types its **kwargs loosely
        finally:
            summaries.cancel()
            reminders.cancel()
            lost_sheets.cancel()
            endings.cancel()
            announcements.cancel()
            usernames.cancel()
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


async def _tell_terms(settings: BotSettings, is_dry_run: bool) -> None:
    caller_key = _required(settings.caller_key, "AVA_CALLER_KEY")
    # None: a dry run, which only reads Yosan and needs no Telegram token.
    token = None if is_dry_run else _required(settings.telegram_bot_token, "TELEGRAM_BOT_TOKEN")
    async with httpx.AsyncClient(base_url=settings.ava_url) as http:
        client = AvaClient(http, caller_key, "telegram")
        for line in await owed_counts(client):
            typer.echo(line)
        if token is None:
            return
        bot = Bot(token)
        try:
            report = await tell_terms(bot, client)
        except AnotherRunInProgress:
            typer.echo("another run is in progress: nothing sent; try again once it ends", err=True)
            raise typer.Exit(code=1) from None
        finally:
            await bot.session.close()
        for line in report_lines(report):
            typer.echo(line)


@app.command("tell-terms")
def tell_terms_command(
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Print who is owed it; send nothing.")
    ] = False,
) -> None:
    """Tell everyone owed it, once, that the terms changed (D106); run by hand after a deploy."""
    asyncio.run(_tell_terms(BotSettings(), is_dry_run=dry_run))
