"""The bot's command line: `ava-bot run`, as the README says."""

from typer.testing import CliRunner

from bot.app import app


def test_run_is_a_named_command() -> None:
    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "Commands" in result.output
    assert "run" in result.output.split("Commands", 1)[1]
