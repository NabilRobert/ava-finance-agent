"""`ava deletions-reapply` without --yes after a restore: it stops, exit 1, when anyone or
anyone's deleted holdings came back, so the restore drill can trust its exit code; with
nothing back it exits 0. Either way it says what --yes does to everyone's wait (bug 293)."""

import uuid
from datetime import UTC, datetime

import pytest
from typer.testing import CliRunner

from ava import cli
from ava.deletion.owner_jobs import ReapplyRun
from ava.deletion.restore_list import ReapplyPlan
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.settings import AvaSettings

PERSON = Owner(kind=OwnerKind.USER, owner_id=uuid.uuid4())
HOLDINGS_BACK = [(uuid.uuid4(), datetime(2026, 12, 10, tzinfo=UTC))]


def _look(monkeypatch: pytest.MonkeyPatch, plan: ReapplyPlan) -> int:
    async def planned(_settings: AvaSettings, is_confirmed: bool) -> ReapplyRun:
        assert not is_confirmed  # a look deletes nothing
        return ReapplyRun(plan)

    monkeypatch.setattr(cli, "run_reapply", planned)
    return CliRunner().invoke(cli.app, ["deletions-reapply"]).exit_code


def test_a_look_that_finds_deleted_holdings_back_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    plan = ReapplyPlan(listed=1, restored=[], unexpected=[], restored_holdings=HOLDINGS_BACK)
    assert _look(monkeypatch, plan) == 1


def test_a_look_that_finds_someone_back_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _look(monkeypatch, ReapplyPlan(listed=1, restored=[PERSON], unexpected=[])) == 1


def test_a_look_that_finds_nothing_back_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _look(monkeypatch, ReapplyPlan(listed=1, restored=[], unexpected=[])) == 0


@pytest.mark.parametrize(
    ("arguments", "said"), [([], cli.RUN_WITH_YES), (["--yes"], cli.WAIT_STARTED_OVER)]
)
def test_with_nobody_back_it_says_whether_everyones_wait_started_over(
    monkeypatch: pytest.MonkeyPatch, arguments: list[str], said: str
) -> None:
    async def planned(_settings: AvaSettings, is_confirmed: bool) -> ReapplyRun:
        assert is_confirmed == ("--yes" in arguments)
        return ReapplyRun(ReapplyPlan(listed=0, restored=[], unexpected=[]), postponed=2)

    monkeypatch.setattr(cli, "run_reapply", planned)
    result = CliRunner().invoke(cli.app, ["deletions-reapply", *arguments])
    lines = result.stdout.splitlines()
    assert lines[-1] == said
    assert ("2 waiting deletions moved to 3 days from now" in lines) == ("--yes" in arguments)
