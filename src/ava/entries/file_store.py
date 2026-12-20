"""Where attachment files live: sealed bytes on the server's own disk (D18).

Postgres keeps the attachment's row (owner, entry, type, size); the file's
bytes go to AVA_FILES_DIR on the VPS that runs Ava, so the database (which
may be hosted elsewhere) never holds them. Each file is already sealed with
its owner's data key and bound to its attachment id (src/ava/crypto.py), so
a copied disk or backup holds nothing readable, and deleting the owner's key
destroys every copy at once.

Files are named by attachment id only, never by anything a user sent, and
written owner-only (0600 in a 0700 folder). A write lands in a temporary
file first and is renamed into place, so a crash never leaves half a file.
"""

import logging
import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from ava.crypto import NONCE_BYTES, Sealed

log = logging.getLogger(__name__)

FILE_MODE = 0o600
FOLDER_MODE = 0o700
SUFFIX = ".sealed"
SHARD_CHARACTERS = 2  # 256 subfolders, so no single folder holds every file


@dataclass(frozen=True)
class FileStore:
    root: Path

    def path_for(self, attachment_id: uuid.UUID) -> Path:
        return self.root / attachment_id.hex[:SHARD_CHARACTERS] / f"{attachment_id}{SUFFIX}"

    def write(self, attachment_id: uuid.UUID, sealed: Sealed) -> None:
        path = self.path_for(attachment_id)
        self.root.mkdir(mode=FOLDER_MODE, parents=True, exist_ok=True)
        path.parent.mkdir(mode=FOLDER_MODE, exist_ok=True)
        temporary = path.with_name(path.name + ".partial")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, FILE_MODE)
        with os.fdopen(descriptor, "wb") as file:
            file.write(sealed.nonce + sealed.ciphertext)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)

    def free_bytes(self) -> int:
        """Free space on the disk the files are on (the same disk as Postgres on the VPS).
        Measured at the nearest folder that exists: the root may not be made yet, and a
        broken one is for `write` to report, as a failed store."""
        folder = self.root
        while not folder.is_dir() and folder != folder.parent:
            folder = folder.parent
        return shutil.disk_usage(folder).free

    def read(self, attachment_id: uuid.UUID) -> Sealed:
        stored = self.path_for(attachment_id).read_bytes()
        return Sealed(stored[:NONCE_BYTES], stored[NONCE_BYTES:])

    def delete(self, attachment_id: uuid.UUID) -> None:
        self.path_for(attachment_id).unlink(missing_ok=True)

    def delete_after_commit(self, attachment_id: uuid.UUID) -> None:
        """For a file whose row is already gone: a disk error leaves a sealed file no row
        points to, which is logged, not raised, since the delete itself has happened. An
        owner's deletion uses `delete`, which raises: there, a file left behind matters."""
        try:
            self.delete(attachment_id)
        except OSError as error:
            log.warning("a deleted receipt's file stayed on disk: %s", type(error).__name__)
