"""The server's backups in folder mode (D44): backup_ava.sh keeps encrypted nights in
BACKUP_DIR and removes old ones only after a complete backup; export_deletions.sh keeps a
deletion list there that only grows. The bucket mode still uploads as before."""

from pathlib import Path

import pytest

from tests.support.backup_harness import ENCRYPTED_PREFIX, Harness, backup_names


@pytest.fixture
def harness(tmp_path: Path) -> Harness:
    harness = Harness(tmp_path)
    harness.use_folder_mode()
    return harness


def _server_files(harness: Harness) -> list[str]:
    return sorted(path.name for path in (harness.server_dir / "ava").iterdir())


def test_folder_backup_keeps_both_halves_encrypted_and_the_marker(harness: Harness) -> None:
    run = harness.run("backup_ava.sh")

    assert run.returncode == 0, run.stderr
    names = _server_files(harness)
    assert [name.rsplit("-", 1)[0] for name in names] == ["ava-complete", "ava-db", "ava-files"]
    for name in names:
        if name.startswith(("ava-db-", "ava-files-")):
            assert (harness.server_dir / "ava" / name).read_text().startswith(ENCRYPTED_PREFIX)
    assert not list(harness.server_dir.glob(".work-*")), "the work folder is left behind"


def test_folder_backup_never_calls_the_bucket(harness: Harness) -> None:
    run = harness.run("backup_ava.sh")

    assert run.returncode == 0, run.stderr
    assert "rclone" not in run.calls
    assert "ava purge" in run.calls
    assert "curl -fsS -m 10 --retry 3 https://hc.example/backup" in run.calls


def test_folder_backup_removes_nights_older_than_six_days(harness: Harness) -> None:
    harness.add_server_backup("20261130T021500Z", age_days=6.1)
    harness.add_server_backup("20261201T021500Z", age_days=5.9)

    run = harness.run("backup_ava.sh")

    assert run.returncode == 0, run.stderr
    names = _server_files(harness)
    assert not set(backup_names("20261130T021500Z")) & set(names)
    assert set(backup_names("20261201T021500Z")) <= set(names)
    assert len(names) == 6


def test_failed_dump_keeps_every_old_night_and_adds_nothing(harness: Harness) -> None:
    harness.add_server_backup("20261130T021500Z", age_days=6.1)

    run = harness.run("backup_ava.sh", FAIL_PG_DUMP="1")

    assert run.returncode != 0
    assert _server_files(harness) == sorted(backup_names("20261130T021500Z"))
    assert not list(harness.server_dir.glob(".work-*"))
    assert "https://hc.example/backup/fail" in run.calls


def test_failed_purge_still_keeps_the_nights_backup(harness: Harness) -> None:
    run = harness.run("backup_ava.sh", FAIL_PURGE="1")

    assert run.returncode != 0
    assert len(_server_files(harness)) == 3


def test_a_missing_app_image_stops_the_backup_before_anything_runs(harness: Harness) -> None:
    run = harness.run("backup_ava.sh", NO_APP_IMAGE="1")

    assert run.returncode != 0
    assert "the ghcr.io/nabilrobert/ava-app:main image is missing" in run.stderr
    assert "pull first" in run.stderr
    assert "pg_dump" not in run.calls and " run " not in run.calls
    assert "https://hc.example/backup/fail" in run.calls


def test_a_missing_app_image_stops_the_deletion_export(harness: Harness) -> None:
    run = harness.run("export_deletions.sh", NO_APP_IMAGE="1")

    assert run.returncode != 0
    assert "purge-deletions" not in run.calls


def test_neither_folder_nor_bucket_stops_with_what_to_set(harness: Harness) -> None:
    harness.use_settings(AGE_RECIPIENT="age1testrecipient")

    run = harness.run("backup_ava.sh")

    assert run.returncode != 0
    assert "set BACKUP_DIR (a local folder) or S3_BUCKET" in run.stderr


def test_bucket_mode_uploads_both_halves_and_the_marker_as_before(harness: Harness) -> None:
    harness.use_settings(
        AGE_RECIPIENT="age1testrecipient",
        S3_BUCKET="test-bucket",
        S3_ACCESS_KEY_ID="test-key-id",
        S3_SECRET_ACCESS_KEY="test-secret",  # noqa: S106 -- a placeholder; rclone is a stand-in
        S3_REGION="test-region",
    )

    run = harness.run("backup_ava.sh")

    assert run.returncode == 0, run.stderr
    assert run.calls.count("rclone copyto") == 2
    assert "rclone rcat :s3:test-bucket/ava/ava-complete-" in run.calls
    assert not harness.server_dir.exists()


def _folder_list(harness: Harness) -> list[str]:
    return (harness.server_dir / "ava-deletions" / "deleted-owners.txt").read_text().split()


def test_folder_deletion_list_only_grows(harness: Harness) -> None:
    harness.server_list.write_text("user:a\nuser:b\n")
    assert harness.run("export_deletions.sh").returncode == 0
    # A server rebuilt from an old backup has a shorter list.
    harness.server_list.write_text("user:a\nbusiness:c\n")

    run = harness.run("export_deletions.sh")

    assert run.returncode == 0, run.stderr
    assert _folder_list(harness) == ["business:c", "user:a", "user:b"]


def test_folder_deletion_list_is_written_even_when_empty(harness: Harness) -> None:
    run = harness.run("export_deletions.sh")

    assert run.returncode == 0, run.stderr
    assert _folder_list(harness) == []
    assert "rclone" not in run.calls
