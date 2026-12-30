"""What both chats ask when a command has one wrong letter (D158): "lapot" gets "Maksudmu
“lapor”? Balas “lapor” untuk melaporkan masalah atau mengusulkan ide." Nothing runs on the
guess (ava/ask/command_slips.py makes it), and no model reads the message.

Only commands that show something or ask first are here, never one that saves, deletes,
agrees, pays or switches. Each chat says which it has, and what it calls them.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal

from ava.ask.command_slips import meant_command
from bot.language import Language

type GuessedCommand = Literal["report", "help", "settings"]

# The spellings a typo may be near, whatever the person's language. "help" itself is too
# short to guess at (command_slips.SHORTEST_GUESSED).
SPELLINGS: Final[Mapping[GuessedCommand, tuple[str, ...]]] = {
    "report": ("lapor", "report"),
    "help": ("bantuan",),
    "settings": ("pengaturan", "settings"),
}


@dataclass(frozen=True)
class TypoLines:
    did_you_mean: str  # {word} {what_it_does}
    what_it_does: Mapping[GuessedCommand, str]


ID: Final = TypoLines(
    did_you_mean="Maksudmu “{word}”? Balas “{word}” untuk {what_it_does}.",
    what_it_does={
        "report": "melaporkan masalah atau mengusulkan ide",
        "help": "melihat semua yang bisa Yosan lakukan",
        "settings": "mengubah bahasa, mata uang utama, atau zona waktu",
    },
)
EN: Final = TypoLines(
    did_you_mean="Did you mean “{word}”? Reply “{word}” to {what_it_does}.",
    what_it_does={
        "report": "report a problem or suggest an idea",
        "help": "see everything Yosan can do",
        "settings": "change your language, home currency or time zone",
    },
)
# Japanese is off (D154): someone still reading Yosan in it gets the English line.
TYPO_LINES: Final[Mapping[Language, TypoLines]] = {"id": ID, "en": EN, "ja": EN}


def typo_question(
    text: str, language: Language, shown_as: Mapping[GuessedCommand, str | None]
) -> str | None:
    """The question for a message that is a command with one wrong letter; None for any other
    message. `shown_as` holds the commands this chat has, each with what the chat calls it;
    None there shows the word the typo is near."""
    command_of = dict[str, GuessedCommand]()
    for command in shown_as:
        command_of.update(dict.fromkeys(SPELLINGS[command], command))
    word = meant_command(text, command_of)
    if word is None:
        return None
    command, lines = command_of[word], TYPO_LINES[language]
    return lines.did_you_mean.format(
        word=shown_as[command] or word, what_it_does=lines.what_it_does[command]
    )
