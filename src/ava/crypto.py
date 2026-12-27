"""Per-owner envelope encryption for files (A8).

Each owner has one random data key. Files are sealed with it (AES-256-GCM);
the data key itself is stored only wrapped by Ava's master key. Deleting the
owner's key row makes every copy of their files in Ava unreadable, without finding
each file ("crypto-shredding"). Not the backups' copies: a backup holds the wrapped
key row too, until it is removed on its seventh day. Backups are encrypted to a key
only the operator holds, and a restore deletes the owner again (docs/backups.md, D121).

`derived_key` gives each use of the master key (email codes, connect codes, the blocked
list, sheet codes) its own key, so the master key itself never hashes what people type.
"""

import hashlib
import hmac
import os
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import owner_keys
from ava.metadata.records import Owner

NONCE_BYTES = 12  # the GCM standard
KEY_WRAP_CONTEXT = b"ava owner data key"


def derived_key(master_key: bytes, label: bytes) -> bytes:
    """A key for one use, named by `label`: HMAC-SHA256 of the label under the master key."""
    return hmac.new(master_key, label, hashlib.sha256).digest()


@dataclass(frozen=True)
class Sealed:
    nonce: bytes
    ciphertext: bytes


def seal(key: bytes, plaintext: bytes, context: bytes) -> Sealed:
    """`context` is bound to the ciphertext: a sealed file can't be swapped onto another row."""
    nonce = os.urandom(NONCE_BYTES)
    return Sealed(nonce, AESGCM(key).encrypt(nonce, plaintext, context))


def open_sealed(key: bytes, sealed: Sealed, context: bytes) -> bytes:
    return AESGCM(key).decrypt(sealed.nonce, sealed.ciphertext, context)


def wrap_data_key(master_key: bytes, data_key: bytes) -> bytes:
    sealed = seal(master_key, data_key, KEY_WRAP_CONTEXT)
    return sealed.nonce + sealed.ciphertext


def unwrap_data_key(master_key: bytes, wrapped: bytes) -> bytes:
    sealed = Sealed(wrapped[:NONCE_BYTES], wrapped[NONCE_BYTES:])
    return open_sealed(master_key, sealed, KEY_WRAP_CONTEXT)


async def owner_data_key(connection: AsyncConnection, master_key: bytes, owner: Owner) -> bytes:
    """The owner's data key, made on first use. Concurrent first uses keep one key."""
    candidate = wrap_data_key(master_key, AESGCM.generate_key(bit_length=256))
    await connection.execute(
        insert(owner_keys)
        .values(owner_kind=owner.kind, owner_id=owner.owner_id, wrapped_key=candidate)
        .on_conflict_do_nothing()
    )
    wrapped = await connection.scalar(
        select(owner_keys.c.wrapped_key).where(
            owner_keys.c.owner_kind == owner.kind, owner_keys.c.owner_id == owner.owner_id
        )
    )
    if wrapped is None:
        raise LookupError(f"no data key for {owner.kind} {owner.owner_id}")
    return unwrap_data_key(master_key, wrapped)
