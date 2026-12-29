"""The bot's commands, by name: the handlers register these, and the tips under a saved
entry (bot/save_tips.py) show them, so a tip can't name a command that isn't there."""

from enum import StrEnum
from typing import Final


class TelegramCommand(StrEnum):
    HELP = "help"
    WEB = "web"
    SUMMARY = "summary"  # with SUMMARY_ON or SUMMARY_OFF after it
    ASSETS = "aset"
    SHEET = "sheet"
    REPORT = "lapor"


SUMMARY_ON: Final = "on"
SUMMARY_OFF: Final = "off"


def typed(command: TelegramCommand, argument: str = "") -> str:
    """The command as a person types it: "/web", "/summary on"."""
    return f"/{command} {argument}".rstrip()
