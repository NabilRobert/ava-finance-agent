"""Telegram's side of the tips under a saved entry (D152): which ones it can show, and
each one's word from the bot's own commands and buttons.

Ava picks the tip when the entry is saved (ava/entries/chat_tips.py); bot/buttons.py puts
it under the saved card, never under one with a photo notice.
"""

from ava.entries.chat_tip_kinds import ChatTip
from ava.parsing.typed_words import BY_CATEGORY_WORDS, LEFT_WORDS, THIS_MONTH_WORDS
from bot.commands import SUMMARY_ON, TelegramCommand, typed
from bot.language import Language
from bot.lines import Lines
from bot.people import BotContext
from bot.tip_lines import TIP_EXAMPLES, chat_offers, tip_line


def offered_tips(context: BotContext) -> list[str]:
    return chat_offers(context.assets_open, context.reports_on)


def _words(language: Language, lines: Lines) -> dict[ChatTip, str]:
    """Each tip's word on Telegram; the photo tip names none."""
    return {
        ChatTip.WEB: typed(TelegramCommand.WEB),
        ChatTip.THIS_MONTH: THIS_MONTH_WORDS[language][0],
        ChatTip.LEFT: LEFT_WORDS[language][0],
        ChatTip.BY_CATEGORY: BY_CATEGORY_WORDS[language][0],
        ChatTip.SAVING_TIPS: TIP_EXAMPLES[ChatTip.SAVING_TIPS][language],
        ChatTip.ANOTHER_DAY: TIP_EXAMPLES[ChatTip.ANOTHER_DAY][language],
        ChatTip.RECEIPT_PHOTO: "",
        ChatTip.CHANGE_CATEGORY: lines.category_button,
        ChatTip.DAILY_SUMMARY: typed(TelegramCommand.SUMMARY, SUMMARY_ON),
        ChatTip.ASSETS: typed(TelegramCommand.ASSETS),
        ChatTip.SHEET: typed(TelegramCommand.SHEET),
        ChatTip.REPORT: typed(TelegramCommand.REPORT),
        ChatTip.HELP: typed(TelegramCommand.HELP),
    }


def telegram_tip_line(tip: object, language: Language, lines: Lines) -> str | None:
    """The tip Ava sent with the save, worded for Telegram; None when there is none, or one
    this bot doesn't know (a newer Ava)."""
    known = {str(each): each for each in ChatTip}
    if not isinstance(tip, str) or tip not in known:
        return None
    return tip_line(known[tip], language, _words(language, lines)[known[tip]])
