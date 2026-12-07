"""Runs the scripts in ops/backup/ for real under bash, for test_backup_*.py.

docker, age, curl and rclone are stand-ins on PATH that log their arguments to
calls.log. The docker stand-in prints a pretend dump or archive, and the server's
deletion list from server-list.txt. age "encrypts" by prefixing its input, so a test can
tell encrypted from readable. rsync is the real one: the pull reads a local folder in
place of the server, which rsync copies without SSH.
"""

import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

OPS_BACKUP = Path(__file__).resolve().parent.parent / "ops" / "backup"
ENCRYPTED_PREFIX = "encrypted:"
PLAIN_DUMP = "plain database dump"
MINUTES_PER_DAY = 24 * 60

_STUBS = {
    "docker": """
case "$*" in
  "image inspect"*) [ -z "${NO_APP_IMAGE:-}" ] ;;
  *pg_dump*) printf '%s' "$PLAIN_DUMP"; [ -z "${FAIL_PG_DUMP:-}" ] ;;
  *" tar "*) printf 'plain files archive' ;;
  *" cat "*) cat "$WORK/server-list.txt" ;;
  *"ava purge-deletions"*) true ;;
  *"ava purge"*) [ -z "${FAIL_PURGE:-}" ] ;;
esac
""",
    "age": f"printf '{ENCRYPTED_PREFIX}'; cat",
    "curl": "true",
    "rclone": "true",
}


@dataclass
class BackupRun:
    returncode: int
    stderr: str
    calls: str


class Harness:
    """A throwaway server folder, Mac folder and settings file, plus the stand-ins."""

    def __init__(self, work: Path) -> None:
        self.work = work
        self.server_dir = work / "server-backups"
        self.mac_dir = work / "mac-backups"
        self.settings = work / "backup.env"
        self.server_list = work / "server-list.txt"
        self.server_list.write_text("")
        stubs = work / "bin"
        stubs.mkdir()
        for tool, body in _STUBS.items():
            stub = stubs / tool
            stub.write_text(f'#!/usr/bin/env bash\necho "{tool} $*" >> "$WORK/calls.log"\n{body}\n')
            stub.chmod(0o755)
        self.path = f"{stubs}{os.pathsep}{os.environ['PATH']}"

    def use_settings(self, **values: str) -> None:
        lines = [f"{key}={value}" for key, value in values.items()]
        self.settings.write_text("\n".join(lines) + "\n")

    def use_folder_mode(self) -> None:
        self.use_settings(
            BACKUP_DIR=str(self.server_dir),
            AGE_RECIPIENT="age1testrecipient",
            BACKUP_HEALTHCHECK_URL="https://hc.example/backup",
            DELETIONS_HEALTHCHECK_URL="https://hc.example/deletions",
        )

    def use_pull_settings(self) -> None:
        self.use_settings(
            PULL_FROM=f"{self.server_dir}/",
            PULL_SSH_KEY="/dev/null",
            MAC_BACKUP_DIR=str(self.mac_dir),
            PULL_HEALTHCHECK_URL="https://hc.example/pull",
        )

    def run(self, script: str, *args: str, **extra_env: str) -> BackupRun:
        calls = self.work / "calls.log"
        calls.write_text("")
        env = {
            "PATH": self.path,
            "HOME": str(self.work),
            "WORK": str(self.work),
            "AVA_BACKUP_ENV": str(self.settings),
            "PLAIN_DUMP": PLAIN_DUMP,
            **extra_env,
        }
        bash = shutil.which("bash") or "/bin/bash"
        # The repo's own scripts, with arguments the tests choose.
        result = subprocess.run(  # noqa: S603
            [bash, str(OPS_BACKUP / script), *args],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        return BackupRun(result.returncode, result.stderr, calls.read_text())

    def add_server_backup(self, stamp: str, age_days: float = 0) -> None:
        """One complete night on the server, made `age_days` ago."""
        folder = self.server_dir / "ava"
        folder.mkdir(parents=True, exist_ok=True)
        for name in backup_names(stamp):
            path = folder / name
            path.write_text(f"{ENCRYPTED_PREFIX}{name}")
            set_age(path, age_days)


def backup_names(stamp: str) -> list[str]:
    return [f"ava-db-{stamp}.dump.age", f"ava-files-{stamp}.tar.age", f"ava-complete-{stamp}"]


def set_age(path: Path, age_days: float) -> None:
    made_at = time.time() - age_days * MINUTES_PER_DAY * 60
    os.utime(path, (made_at, made_at))
