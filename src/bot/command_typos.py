"""A command with one wrong letter on Telegram (D158), "lapot" or "/lapot": the bot asks
which was meant (bot/typo_lines.py) and runs nothing.

Without the slash it is asked last, where the message would have become a question for the
model (handlers.py: entry_from_text). With it, an unknown command had no reply at all; one
near no command still has none. Neither is asked while the bot waits for an answer or a
report waits for Send: a new /lapor would drop that report.
"""

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.types import Message, User

from bot.approval import approved_router
from bot.commands import TelegramCommand, typed
from bot.language import language_of
from bot.people import BotContext
from bot.typo_lines import GuessedCommand, typo_question


def question_about(text: str, who: User | None, context: BotContext) -> str | None:
    """The question for `text`; None when it is no typo of a command Telegram has. Settings
    are the web's here, so they have no word."""
    shown_as: dict[GuessedCommand, str | None] = {"help": None}
    if context.reports_on:
        shown_as["report"] = typed(TelegramCommand.REPORT)
    return typo_question(text, language_of(who), shown_as)


async def ask_about_typo(message: Message, context: BotContext, text: str) -> bool:
    """True if `text` was a typo and the question was sent."""
    question = question_about(text, message.from_user, context)
    if question is not None:
        await message.answer(question, parse_mode=None)
    return question is not None


async def _is_command_typo(message: Message, context: BotContext) -> bool:
    return question_about(message.text or "", message.from_user, context) is not None


async def on_command_typo(message: Message, context: BotContext) -> None:
    await ask_about_typo(message, context, message.text or "")


def command_typos_router() -> Router:
    """Included last (app.py), so every real command is read first. A fresh router each time:
    aiogram attaches a router to one dispatcher only."""
    approved = approved_router("command typos")
    approved.message(F.text.startswith("/"), StateFilter(None), _is_command_typo)(on_command_typo)
    return approved
