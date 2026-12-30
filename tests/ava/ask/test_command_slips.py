"""A command with one wrong letter (D158): asked about, never run, and never guessed from a
real word, a short word or a message with anything else in it."""

import pytest

from ava.ask.command_slips import meant_command

COMMANDS = ("lapor", "bantuan", "pengaturan", "paket", "report", "settings", "help")


@pytest.mark.parametrize(
    ("typed", "command"),
    [
        ("lapot", "lapor"),  # one changed
        ("laporr", "lapor"),  # one extra
        ("lapro", "lapor"),  # two swapped
        ("bantan", "bantuan"),  # one missing
        ("bantuna", "bantuan"),
        ("pengaturna", "pengaturan"),
        ("pakrt", "paket"),
        ("reprot", "report"),
        ("setings", "settings"),
        ("/lapot", "lapor"),
        ("Lapot!", "lapor"),
    ],
)
def test_one_wrong_letter_is_the_command_it_is_near(typed: str, command: str) -> None:
    assert meant_command(typed, COMMANDS) == command


@pytest.mark.parametrize(
    "word", ["lapar", "rapor", "jaket", "raket", "palet", "repot", "resort", "bantuin", "packet"]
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
    assert meant_command("pakrt", ("lapor", "bantuan")) is None
