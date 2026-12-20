"""`ava deletions-reapply` without --yes after a restore: it stops, exit 1, when anyone or
anyone's deleted holdings came back, so the restore drill can trust its exit code; with
nothing back it exits 0."""

import uuid
from datetime import UTC, datetime

import pytest
from typer.testing import CliRunner

from ava import cli
from ava.deletion.restore_list import ReapplyPlan
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.settings import AvaSettings

PERSON = Owner(kind=OwnerKind.USER, owner_id=uuid.uuid4())
HOLDINGS_BACK = [(uuid.uuid4(), datetime(2026, 12, 10, tzinfo=UTC))]


def _look(monkeypatch: pytest.MonkeyPatch, plan: ReapplyPlan) -> int:
    async def planned(_settings: AvaSettings, is_confirmed: bool) -> tuple[ReapplyPlan, int]:
        assert not is_confirmed  # a look deletes nothing
        return plan, 0

    monkeypatch.setattr(cli, "run_reapply", planned)
    return CliRunner().invoke(cli.app, ["deletions-reapply"]).exit_code


def test_a_look_that_finds_deleted_holdings_back_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    plan = ReapplyPlan(listed=1, restored=[], unexpected=[], restored_holdings=HOLDINGS_BACK)
    assert _look(monkeypatch, plan) == 1


def test_a_look_that_finds_someone_back_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _look(monkeypatch, ReapplyPlan(listed=1, restored=[PERSON], unexpected=[])) == 1


def test_a_look_that_finds_nothing_back_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _look(monkeypatch, ReapplyPlan(listed=1, restored=[], unexpected=[])) == 0
