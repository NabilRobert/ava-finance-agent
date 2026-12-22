"""The Mac's side of the folder-mode backups (D44): pull_backups.sh only adds copies and
keeps 7 days; check_bucket.sh merges every dated copy of the deletion list."""

from pathlib import Path

import pytest

from tests.support.backup_harness import Harness, backup_names, set_age

TONIGHT = "20261207T021500Z"


@pytest.fixture
def harness(tmp_path: Path) -> Harness:
    harness = Harness(tmp_path)
    harness.use_pull_settings()
    harness.add_server_backup(TONIGHT)
    server_lists = harness.server_dir / "ava-deletions"
    server_lists.mkdir()
    (server_lists / "deleted-owners.txt").write_text("user:a\n")
    return harness


def _set_server_list(harness: Harness, text: str) -> None:
    (harness.server_dir / "ava-deletions" / "deleted-owners.txt").write_text(text)


def _list_copies(harness: Harness) -> list[Path]:
    return sorted((harness.mac_dir / "ava-deletions").glob("deleted-owners-*.txt"))


def test_pull_copies_every_backup_and_the_list(harness: Harness) -> None:
    run = harness.run("pull_backups.sh")

    assert run.returncode == 0, run.stderr
    pulled = sorted(path.name for path in (harness.mac_dir / "ava").iterdir())
    assert pulled == sorted(backup_names(TONIGHT))
    assert [copy.read_text() for copy in _list_copies(harness)] == ["user:a\n"]
    assert "https://hc.example/pull" in run.calls


def test_a_backup_overwritten_on_the_server_never_replaces_the_macs_copy(
    harness: Harness,
) -> None:
    harness.run("pull_backups.sh")
    db_name = f"ava-db-{TONIGHT}.dump.age"
    (harness.server_dir / "ava" / db_name).write_text("rewritten by whoever took the server")

    run = harness.run("pull_backups.sh")

    assert run.returncode == 0, run.stderr
    assert "rewritten" not in (harness.mac_dir / "ava" / db_name).read_text()


def test_a_backup_gone_from_the_server_stays_on_the_mac(harness: Harness) -> None:
    harness.add_server_backup("20261206T021500Z", age_days=1)
    harness.run("pull_backups.sh")
    for name in backup_names("20261206T021500Z"):
        (harness.server_dir / "ava" / name).unlink()

    harness.run("pull_backups.sh")

    assert (harness.mac_dir / "ava" / "ava-complete-20261206T021500Z").exists()


def test_a_changed_list_is_saved_as_a_new_copy_and_the_old_one_kept(harness: Harness) -> None:
    harness.run("pull_backups.sh")
    _set_server_list(harness, "")  # shortened by whoever took the server

    run = harness.run("pull_backups.sh")

    assert run.returncode == 0, run.stderr
    assert sorted(copy.read_text() for copy in _list_copies(harness)) == ["", "user:a\n"]


def test_an_unchanged_list_adds_no_copy(harness: Harness) -> None:
    harness.run("pull_backups.sh")

    harness.run("pull_backups.sh")

    assert len(_list_copies(harness)) == 1


def test_pull_removes_mac_copies_older_than_six_days(harness: Harness) -> None:
    harness.add_server_backup("20261130T021500Z", age_days=6.1)
    harness.add_server_backup("20261201T021500Z", age_days=5.9)

    run = harness.run("pull_backups.sh")

    assert run.returncode == 0, run.stderr
    pulled = {path.name for path in (harness.mac_dir / "ava").iterdir()}
    assert not set(backup_names("20261130T021500Z")) & pulled
    assert set(backup_names("20261201T021500Z")) <= pulled


def test_an_unreachable_server_leaves_even_old_mac_copies(harness: Harness) -> None:
    harness.run("pull_backups.sh")
    # Days pass with the server gone: the Mac's copies are now past the 6-day limit.
    for path in (harness.mac_dir / "ava").iterdir():
        set_age(path, 6.1)
    harness.use_settings(
        PULL_FROM=f"{harness.work}/no-such-server/",
        PULL_SSH_KEY="/dev/null",
        MAC_BACKUP_DIR=str(harness.mac_dir),
        PULL_HEALTHCHECK_URL="https://hc.example/pull",
    )

    run = harness.run("pull_backups.sh")

    assert run.returncode != 0
    pulled = sorted(path.name for path in (harness.mac_dir / "ava").iterdir())
    assert pulled == sorted(backup_names(TONIGHT))
    assert "https://hc.example/pull/fail" in run.calls


def test_pull_fails_when_the_newest_complete_backup_is_over_two_days_old(
    harness: Harness,
) -> None:
    for name in backup_names(TONIGHT):
        (harness.server_dir / "ava" / name).unlink()
    harness.add_server_backup("20261204T021500Z", age_days=3)

    run = harness.run("pull_backups.sh")

    assert run.returncode != 0
    assert "no complete backup from the last 2 days" in run.stderr
    assert "https://hc.example/pull/fail" in run.calls


def test_check_merges_every_dated_copy_of_the_list(harness: Harness) -> None:
    lists = harness.mac_dir / "ava-deletions"
    lists.mkdir(parents=True)
    (lists / "deleted-owners-20261205.txt").write_text("user:a\nuser:b\n")
    (lists / "deleted-owners-20261206.txt").write_text("")
    (lists / "deleted-owners-20261207.txt").write_text("user:a\nbusiness:c\n")
    merged = harness.work / "merged.txt"

    run = harness.run("check_bucket.sh", str(harness.mac_dir), str(merged))

    assert run.returncode == 0, run.stderr
    assert merged.read_text().split() == ["business:c", "user:a", "user:b"]


def test_check_fails_when_the_folder_has_no_copy_of_the_list(harness: Harness) -> None:
    (harness.mac_dir / "ava-deletions").mkdir(parents=True)

    run = harness.run("check_bucket.sh", str(harness.mac_dir), str(harness.work / "merged.txt"))

    assert run.returncode != 0
    assert "holds no copy of the deletion list" in run.stderr
