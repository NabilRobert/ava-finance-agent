"""A command with one wrong letter (D158): asked about, never run, and never guessed from a
real word, a short word or a message with anything else in it."""

import re
from importlib.resources import files
from pathlib import Path

import pytest

from ava.ask.command_slips import meant_command

COMMANDS = ("lapor", "bantuan", "pengaturan", "report", "settings", "help")


@pytest.mark.parametrize(
    ("typed", "command"),
    [
        ("lapot", "lapor"),  # one changed
        ("laporr", "lapor"),  # one extra
        ("lapro", "lapor"),  # two swapped
        ("bantan", "bantuan"),  # one missing
        ("bantuna", "bantuan"),
        ("pengaturna", "pengaturan"),
        ("reprot", "report"),
        ("setings", "settings"),
        ("/lapot", "lapor"),
        ("Lapot!", "lapor"),
    ],
)
def test_one_wrong_letter_is_the_command_it_is_near(typed: str, command: str) -> None:
    assert meant_command(typed, COMMANDS) == command


@pytest.mark.parametrize(
    "word", ["lapar", "rapor", "labor", "batuan", "bantuin", "repot", "repost", "resort"]
)
def test_a_real_word_is_no_typo(word: str) -> None:
    assert meant_command(word, COMMANDS) is None


@pytest.mark.parametrize("command", COMMANDS)
def test_the_command_itself_is_no_typo(command: str) -> None:
    assert meant_command(command, COMMANDS) is None


@pytest.mark.parametrize(
    "message",
    ["lapot 20rb", "mau lapot", "lapr", "hlep", "helpp", "lapo7", "lxpxr", "", "/", "lapot?!x"],
)
def test_anything_else_is_not_guessed(message: str) -> None:
    assert meant_command(message, COMMANDS) is None


def test_a_word_near_two_commands_is_not_guessed() -> None:
    assert meant_command("lapoz", ("lapor", "lapos")) is None


def test_a_command_the_chat_does_not_have_is_not_offered() -> None:
    assert meant_command("setings", ("lapor", "bantuan")) is None


def _words_in_word_files() -> set[str]:
    """Every word in the repo's word lists, all of Ava's data files."""
    found = set[str]()
    for path in Path(str(files("ava"))).rglob("*"):
        if path.suffix in (".txt", ".toml"):
            found.update(re.findall(r"[a-z]+", path.read_text().lower()))
    return found


@pytest.mark.parametrize(
    ("command", "other_forms"),  # of the command's own word, so asking is right
    [
        ("lapor", []),
        ("bantuan", []),
        ("pengaturan", []),
        ("report", ["reports"]),
        ("settings", ["setting"]),
    ],
)
def test_no_other_word_in_the_word_lists_is_taken_for_a_typo(
    command: str, other_forms: list[str]
) -> None:
    words = _words_in_word_files()
    assert len(words) > 1000  # the lists were found
    assert [word for word in sorted(words) if meant_command(word, (command,))] == other_forms
