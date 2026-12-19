"""The optional web password (D74): Argon2id hashes, checked off the event loop, two at a time.

The profile is OWASP's lighter Argon2id choice (19 MiB, 2 passes, 1 lane) rather than
argon2-cffi's default 64 MiB. The capacity check found that 20 sign-ins at once on the
default profile would take about 1.3 GB and both cores of the small server. Hashing runs in a
worker thread and takes one of two slots there, so a burst of sign-ins waits in line instead
of starving Ava's other requests. The slots are a thread semaphore, not an asyncio one, so they
belong to no event loop.

A password is at least 10 characters with no other rules (NIST SP 800-63B). An email with
no account still costs one hash (`DUMMY_HASH`), so the time a wrong guess takes never says
whether the email has an account.
"""

import asyncio
import threading

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 200  # long passphrases are fine; megabytes of "password" are not
HASHES_AT_ONCE = 2  # the server has 2 vCPUs

_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
_slots = threading.BoundedSemaphore(HASHES_AT_ONCE)
DUMMY_HASH = _hasher.hash("an account that does not exist")


def is_acceptable(password: str) -> bool:
    return MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH


def _hash(password: str) -> str:
    with _slots:
        return _hasher.hash(password)


def _matches(stored_hash: str, password: str) -> bool:
    with _slots:
        try:
            return _hasher.verify(stored_hash, password)
        except (VerificationError, InvalidHashError):
            return False


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hash, password)


async def password_matches(stored_hash: str | None, password: str) -> bool:
    """Whether `password` is the one behind `stored_hash`. None (no account, no password)
    still costs one hash and answers False."""
    matches = await asyncio.to_thread(_matches, stored_hash or DUMMY_HASH, password)
    return matches and stored_hash is not None
