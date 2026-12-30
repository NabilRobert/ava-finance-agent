"""`ava rules` (D157): lists every rule, and `off` refuses a guard rail before it touches the
database. The database's own switching is in tests/ava/ask/test_rule_switches.py."""

from collections.abc import Awaitable, Callable

import pytest
from sqlalchemy.ext.asyncio import AsyncConnection
from typer.testing import CliRunner

from ava import cli, rules_cli
from ava.metadata.code_rules import CodeRule


async def _no_database[T](_work: Callable[[AsyncConnection], Awaitable[T]]) -> T:
    raise AssertionError("the command reached the database")


async def _no_rows(_work: Callable[[AsyncConnection], Awaitable[object]]) -> dict[str, object]:
    return {}  # what _switch_rows reads when no switch was ever changed


def test_rules_off_refuses_a_guard_rail(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rules_cli, "_with_connection", _no_database)

    result = CliRunner().invoke(cli.app, ["rules", "off", "secrets"])

    assert result.exit_code == 1
    assert "secrets is a guard rail" in result.output


def test_rules_off_refuses_a_rule_it_does_not_know(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rules_cli, "_with_connection", _no_database)

    assert CliRunner().invoke(cli.app, ["rules", "off", "kind_line"]).exit_code == 2


def test_rules_lists_every_rule_as_on_when_none_changed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rules_cli, "_with_connection", _no_rows)

    result = CliRunner().invoke(cli.app, ["rules"])

    assert result.exit_code == 0
    assert result.output.splitlines() == [rules_cli.rule_line(rule, None) for rule in CodeRule]
    assert "secrets: on (guard rail, never changed)" in result.output
