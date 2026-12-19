"""The optional web password (D74): Argon2id hashes, checked off the event loop, two at a time.

The profile is OWASP's lighter Argon2id choice (19 MiB, 2 passes, 1 lane) rather than
argon2-cffi's default 64 MiB. The capacity check found that 20 sign-ins at once on the
default profile would take about 1.3 GB and both cores of the small server. Hashing runs on
its own two threads (`_hashing`), so a burst of sign-ins waits in that pool's queue as pending
work. It never holds asyncio's shared threads, which write receipts and shrink photos (bug 64:
waiting for a slot inside a shared thread stalled them). The pool belongs to no event loop.

A password is at least 10 characters with no other rules (NIST SP 800-63B). An email with
no account still costs one hash (`DUMMY_HASH`), so the time a wrong guess takes never says
whether the email has an account.
"""

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 200  # long passphrases are fine; megabytes of "password" are not
HASHES_AT_ONCE = 2  # the server has 2 vCPUs

_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
_hashing = ThreadPoolExecutor(max_workers=HASHES_AT_ONCE, thread_name_prefix="argon2")
DUMMY_HASH = _hasher.hash("an account that does not exist")


def is_acceptable(password: str) -> bool:
    return MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH


def _matches(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


async def _on_hashing_threads[T](work: Callable[..., T], *args: str) -> T:
    return await asyncio.get_running_loop().run_in_executor(_hashing, work, *args)


async def hash_password(password: str) -> str:
    return await _on_hashing_threads(_hasher.hash, password)


async def password_matches(stored_hash: str | None, password: str) -> bool:
    """Whether `password` is the one behind `stored_hash`. None (no account, no password)
    still costs one hash and answers False."""
    matches = await _on_hashing_threads(_matches, stored_hash or DUMMY_HASH, password)
    return matches and stored_hash is not None
